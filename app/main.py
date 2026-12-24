import os, json, time, logging
from datetime import datetime, timezone
from uuid import uuid4
import redis
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .db import Base, engine, get_db
from .models import Transaction, PaymentEvent, AuditEntry, ApprovalRequest, SimulatedExecution
from ml.predictor import predict
from app.agents.workflow import investigate_transaction
from app.risk.policy import evaluate_risk
app=FastAPI(title="Countersign API",version="0.4.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
cache=redis.Redis.from_url(os.getenv("REDIS_URL","redis://localhost:6379/0"),decode_responses=True)

# Structured application logging. Never log request bodies or payment credentials.
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(message)s",
)
logger = logging.getLogger("countersign")

HTTP_REQUESTS = Counter(
    "countersign_http_requests_total",
    "Total HTTP requests handled by Countersign",
    ["method", "route", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "countersign_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "route"],
)
IN_PROGRESS_REQUESTS = Gauge(
    "countersign_http_requests_in_progress",
    "Number of HTTP requests currently being processed",
)
def now(): return datetime.now(timezone.utc).isoformat()


@app.middleware("http")
async def observability_middleware(request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    start = time.perf_counter()
    method = request.method
    route_label = request.url.path
    status_code = 500
    IN_PROGRESS_REQUESTS.inc()

    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception:
        logger.exception(json.dumps({
            "event": "request_failed",
            "request_id": request_id,
            "method": method,
            "path": request.url.path,
        }))
        raise
    finally:
        duration = time.perf_counter() - start
        route = getattr(request.scope.get("route"), "path", route_label)
        HTTP_REQUESTS.labels(method, route, str(status_code)).inc()
        HTTP_REQUEST_DURATION.labels(method, route).observe(duration)
        IN_PROGRESS_REQUESTS.dec()
        logger.info(json.dumps({
            "event": "http_request",
            "request_id": request_id,
            "method": method,
            "route": route,
            "status_code": status_code,
            "duration_ms": round(duration * 1000, 2),
        }))


@app.get("/metrics", include_in_schema=False)
def metrics():
    from fastapi.responses import Response
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health/live")
def liveness():
    return {"status": "alive", "service": "countersign-api"}


@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
    try:
        cache.ping()
        checks["redis"] = "ok"
    except redis.RedisError:
        checks["redis"] = "unavailable"

    ready = all(value == "ok" for value in checks.values())
    return {
        "status": "ready" if ready else "not_ready",
        "checks": checks,
    }
class EventIn(BaseModel):
    provider: str=Field(pattern="^(gateway|bank|ledger)$")
    transaction_id: str=Field(min_length=1,max_length=100)
    event_id: str=Field(min_length=1,max_length=150)
    amount: float=Field(gt=0)
    currency: str=Field(min_length=3,max_length=3)
    status: str=Field(pattern="^(PENDING|SUCCESS|FAILED|UNKNOWN)$")
    reference: str|None=None


class FailureFeatures(BaseModel):
    amount: float = Field(gt=0)
    gateway_latency_ms: float = Field(ge=0)
    retry_count: int = Field(ge=0, le=100)
    webhook_delay_sec: float = Field(ge=0)
    bank_confirmed: int = Field(ge=0, le=1)
    gateway_status_code: int = Field(ge=100, le=599)
    ledger_lag_sec: float = Field(ge=0)
    duplicate_event_count: int = Field(ge=0, le=100)
    hour_of_day: int = Field(ge=0, le=23)

@app.post("/predict-failure")
def predict_failure(features: FailureFeatures):
    try:
        return predict(features.model_dump())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

def audit(db,txid,action,details): db.add(AuditEntry(transaction_id=txid,action=action,details=details))
@app.on_event("startup")
def startup(): Base.metadata.create_all(bind=engine)
@app.get("/")
def root(): return {"service":"Countersign API","version":"0.2.0","docs":"/docs"}
@app.get("/health")
def health(db:Session=Depends(get_db)):
    checks={}
    try: db.execute(text("SELECT 1")); checks["database"]="ok"
    except Exception: checks["database"]="unavailable"
    try: cache.ping(); checks["redis"]="ok"
    except redis.RedisError: checks["redis"]="unavailable"
    return {"status":"ok" if all(v=="ok" for v in checks.values()) else "degraded","checks":checks}
@app.post("/events",status_code=201)
def ingest(e:EventIn,db:Session=Depends(get_db)):
    old=db.scalar(select(PaymentEvent).where(PaymentEvent.event_id==e.event_id))
    if old: return {"accepted":True,"duplicate":True,"event_id":e.event_id,"transaction_id":old.transaction_id}
    tx=db.get(Transaction,e.transaction_id)
    if tx is None:
        tx=Transaction(transaction_id=e.transaction_id,amount=e.amount,currency=e.currency,providers={})
        db.add(tx); db.flush()
    elif float(tx.amount)!=e.amount or tx.currency!=e.currency: tx.data_conflict=True
    p=dict(tx.providers or {})
    p[e.provider]={"status":e.status,"event_id":e.event_id,"reference":e.reference,"received_at":now()}
    tx.providers=p
    db.add(PaymentEvent(event_id=e.event_id,transaction_id=e.transaction_id,provider=e.provider,amount=e.amount,currency=e.currency,status=e.status,reference=e.reference))
    audit(db,e.transaction_id,"EVENT_INGESTED",{"provider":e.provider,"event_id":e.event_id,"status":e.status})
    try: db.commit()
    except IntegrityError:
        db.rollback()
        old=db.scalar(select(PaymentEvent).where(PaymentEvent.event_id==e.event_id))
        if old: return {"accepted":True,"duplicate":True,"event_id":e.event_id,"transaction_id":old.transaction_id}
        raise HTTPException(409,"Conflicting event; inspect transaction before retrying")
    try: cache.delete("tx:"+e.transaction_id)
    except redis.RedisError: pass
    return {"accepted":True,"duplicate":False,"transaction_id":e.transaction_id}


@app.get("/transactions")
def list_transactions(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Transaction).order_by(Transaction.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "transaction_id": tx.transaction_id,
            "amount": float(tx.amount),
            "currency": tx.currency,
            "data_conflict": tx.data_conflict,
            "providers": tx.providers or {},
            "latest_reconciliation": tx.latest_reconciliation,
            "created_at": tx.created_at.isoformat() if tx.created_at else None,
        }
        for tx in rows
    ]

@app.get("/transactions/{txid}")
def get_tx(txid:str,db:Session=Depends(get_db)):
    key="tx:"+txid
    try:
        cached=cache.get(key)
        if cached: return json.loads(cached)
    except redis.RedisError: pass
    tx=db.get(Transaction,txid)
    if tx is None: raise HTTPException(404,"Transaction not found")
    result={"transaction_id":tx.transaction_id,"amount":float(tx.amount),"currency":tx.currency,"data_conflict":tx.data_conflict,"providers":tx.providers,"latest_reconciliation":tx.latest_reconciliation,"created_at":tx.created_at.isoformat() if tx.created_at else None}
    try: cache.setex(key,30,json.dumps(result))
    except redis.RedisError: pass
    return result
@app.post("/reconcile/{txid}")
def reconcile(txid:str,db:Session=Depends(get_db)):
    tx=db.get(Transaction,txid)
    if tx is None: raise HTTPException(404,"Transaction not found")
    p=tx.providers or {}; required={"gateway","bank","ledger"}; missing=sorted(required-set(p))
    s={k:v["status"] for k,v in p.items()}
    if tx.data_conflict: outcome,reason="ESCALATE","Amount or currency conflict"
    elif missing: outcome,reason="WAIT","Missing provider evidence: "+", ".join(missing)
    elif s["gateway"]=="SUCCESS" and s["bank"]=="SUCCESS" and s["ledger"]=="PENDING": outcome,reason="LEDGER_CREDIT_MISSING","Gateway and bank succeeded but ledger is pending"
    elif s["gateway"]=="FAILED" or s["bank"]=="FAILED": outcome,reason="ESCALATE","A payment source reports failure"
    elif len(set(s.values()))==1 and s["ledger"]=="SUCCESS": outcome,reason="CONSISTENT_SUCCESS","All providers report success"
    else: outcome,reason="ESCALATE","Provider states disagree or are not safely classifiable"
    result={"transaction_id":txid,"outcome":outcome,"reason":reason,"provider_statuses":s,"missing_providers":missing,"recommended_action":"REQUEST_HUMAN_APPROVAL" if outcome=="LEDGER_CREDIT_MISSING" else "NO_ACTION","reconciled_at":now()}
    tx.latest_reconciliation=result; audit(db,txid,"RECONCILED",result); db.commit()
    try: cache.delete("tx:"+txid)
    except redis.RedisError: pass
    return result
@app.get("/audit/{txid}")
def get_audit(txid:str,db:Session=Depends(get_db)):
    rows=db.scalars(select(AuditEntry).where(AuditEntry.transaction_id==txid).order_by(AuditEntry.id)).all()
    return [{"audit_id":r.id,"transaction_id":r.transaction_id,"action":r.action,"details":r.details,"timestamp":r.created_at.isoformat() if r.created_at else None} for r in rows]
@app.get("/demo/scenario")
def demo(db:Session=Depends(get_db)):
    txid="demo-"+str(uuid4())[:8]
    for provider,status,ref in [("gateway","SUCCESS","GW-REF"),("bank","SUCCESS","BANK-REF"),("ledger","PENDING","LEDGER-REF")]:
        ingest(EventIn(provider=provider,transaction_id=txid,event_id=str(uuid4()),amount=10000,currency="INR",status=status,reference=ref),db)
    return {"transaction_id":txid,"message":"Demo transaction created"}


class InvestigationRequest(BaseModel):
    # Optional ML output can be passed in as advisory context. No payment action is executed.
    prediction: dict | None = None


class ApprovalCreateRequest(BaseModel):
    requested_action: str = Field(min_length=3, max_length=80)
    requested_by: str = Field(default="countersign-system", min_length=2, max_length=100)


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")
    reviewer: str = Field(min_length=2, max_length=100)
    reason: str = Field(min_length=3, max_length=500)


@app.post("/investigate/{txid}")
def investigate(txid: str, request: InvestigationRequest | None = None, db: Session = Depends(get_db)):
    tx = db.get(Transaction, txid)
    if tx is None:
        raise HTTPException(404, "Transaction not found")

    transaction = {
        "transaction_id": tx.transaction_id,
        "amount": float(tx.amount),
        "currency": tx.currency,
        "data_conflict": tx.data_conflict,
        "providers": tx.providers or {},
    }
    try:
        result = investigate_transaction(transaction, request.prediction if request else None)
    except Exception as exc:
        raise HTTPException(500, f"Investigation workflow failed: {exc}") from exc

    audit(db, txid, "AI_INVESTIGATION_COMPLETED", result)
    db.commit()
    try:
        cache.delete("tx:" + txid)
    except redis.RedisError:
        pass
    return result


@app.post("/risk-assess/{txid}")
def risk_assess(txid: str, db: Session = Depends(get_db)):
    tx = db.get(Transaction, txid)
    if tx is None:
        raise HTTPException(404, "Transaction not found")

    providers = tx.providers or {}
    missing = sorted({"gateway", "bank", "ledger"} - set(providers))
    statuses = {name: item.get("status", "UNKNOWN") for name, item in providers.items()}

    if tx.data_conflict:
        outcome = "ESCALATE"
    elif missing:
        outcome = "WAIT"
    elif (statuses.get("gateway") == "SUCCESS"
          and statuses.get("bank") == "SUCCESS"
          and statuses.get("ledger") == "PENDING"):
        outcome = "LEDGER_CREDIT_MISSING"
    elif all(statuses.get(name) == "SUCCESS" for name in ("gateway", "bank", "ledger")):
        outcome = "CONSISTENT_SUCCESS"
    else:
        outcome = "ESCALATE"

    result = evaluate_risk(
        amount=float(tx.amount),
        currency=tx.currency,
        data_conflict=tx.data_conflict,
        reconciliation_outcome=outcome,
        missing_providers=missing,
    )
    audit(db, txid, "RISK_ASSESSMENT_COMPLETED", result)
    db.commit()
    return {"transaction_id": txid, **result}


@app.post("/approvals/{txid}", status_code=201)
def create_approval(txid: str, request: ApprovalCreateRequest, db: Session = Depends(get_db)):
    """Create a pending approval request; this does not execute a payment or ledger update."""
    tx = db.get(Transaction, txid)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if request.requested_action not in {
        "PREPARE_LEDGER_REPAIR_FOR_APPROVAL",
        "ESCALATE_TO_OPERATIONS",
        "CLOSE_CASE",
    }:
        raise HTTPException(status_code=400, detail="Requested action is not allowlisted")

    approval = ApprovalRequest(
        approval_id=str(uuid4()),
        transaction_id=txid,
        requested_action=request.requested_action,
        requested_by=request.requested_by,
        status="PENDING",
    )
    db.add(approval)
    audit(db, txid, "APPROVAL_REQUEST_CREATED", {
        "approval_id": approval.approval_id,
        "requested_action": request.requested_action,
        "status": "PENDING",
    })
    db.commit()
    db.refresh(approval)

    return {
        "approval_id": approval.approval_id,
        "transaction_id": txid,
        "requested_action": approval.requested_action,
        "status": approval.status,
        "execution_status": "NOT_EXECUTED",
    }




@app.get("/approvals")
def list_approvals(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "approval_id": row.approval_id,
            "transaction_id": row.transaction_id,
            "requested_action": row.requested_action,
            "status": row.status,
            "requested_by": row.requested_by,
            "reviewed_by": row.reviewed_by,
            "review_reason": row.review_reason,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        }
        for row in rows
    ]

@app.get("/approvals/{approval_id}")
def get_approval(approval_id: str, db: Session = Depends(get_db)):
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return {
        "approval_id": approval.approval_id,
        "transaction_id": approval.transaction_id,
        "requested_action": approval.requested_action,
        "status": approval.status,
        "requested_by": approval.requested_by,
        "reviewed_by": approval.reviewed_by,
        "review_reason": approval.review_reason,
        "created_at": approval.created_at.isoformat() if approval.created_at else None,
        "reviewed_at": approval.reviewed_at.isoformat() if approval.reviewed_at else None,
        "execution_status": "NOT_EXECUTED",
    }


@app.post("/approvals/{approval_id}/decision")
def decide_approval(
    approval_id: str,
    request: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
):
    """Record an approval decision. APPROVE only authorizes a later simulated step."""
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if approval.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Approval is already {approval.status}")

    approval.status = "APPROVED" if request.decision == "APPROVE" else "REJECTED"
    approval.reviewed_by = request.reviewer
    approval.review_reason = request.reason
    approval.reviewed_at = datetime.now(timezone.utc)

    audit(db, approval.transaction_id, "APPROVAL_DECISION_RECORDED", {
        "approval_id": approval.approval_id,
        "decision": approval.status,
        "reviewer": request.reviewer,
        "reason": request.reason,
        "execution_status": "NOT_EXECUTED",
    })
    db.commit()
    db.refresh(approval)

    return {
        "approval_id": approval.approval_id,
        "transaction_id": approval.transaction_id,
        "status": approval.status,
        "reviewed_by": approval.reviewed_by,
        "review_reason": approval.review_reason,
        "execution_status": "NOT_EXECUTED",
        "message": (
            "Approval recorded. No ledger or payment mutation was performed."
            if approval.status == "APPROVED"
            else "Rejection recorded. No ledger or payment mutation was performed."
        ),
    }


@app.post("/approvals/{approval_id}/execute")
def execute_approved_action(approval_id: str, db: Session = Depends(get_db)):
    """
    Run an allowlisted SIMULATION after approval.
    This endpoint never connects to a bank, payment gateway, or real-money ledger.
    """
    approval = db.scalar(
        select(ApprovalRequest)
        .where(ApprovalRequest.approval_id == approval_id)
        .with_for_update()
    )
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval request not found")

    existing = db.scalar(
        select(SimulatedExecution).where(
            SimulatedExecution.approval_id == approval_id
        )
    )
    if existing is not None:
        return {
            "execution_id": existing.execution_id,
            "approval_id": approval_id,
            "transaction_id": existing.transaction_id,
            "status": existing.status,
            "result": existing.result,
            "idempotent_replay": True,
            "execution_mode": "SIMULATION_ONLY",
        }

    if approval.status != "APPROVED":
        raise HTTPException(
            status_code=409,
            detail="Execution requires an APPROVED request",
        )

    if approval.requested_action != "PREPARE_LEDGER_REPAIR_FOR_APPROVAL":
        raise HTTPException(
            status_code=400,
            detail="This phase only supports the simulated ledger-repair action",
        )

    tx = db.scalar(
        select(Transaction)
        .where(Transaction.transaction_id == approval.transaction_id)
        .with_for_update()
    )
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    providers = dict(tx.providers or {})
    gateway = providers.get("gateway", {}).get("status")
    bank = providers.get("bank", {}).get("status")
    ledger = providers.get("ledger", {}).get("status")

    if tx.data_conflict:
        raise HTTPException(
            status_code=409,
            detail="Execution blocked: transaction has an amount or currency conflict",
        )
    if gateway != "SUCCESS" or bank != "SUCCESS" or ledger != "PENDING":
        raise HTTPException(
            status_code=409,
            detail="Execution blocked: provider evidence no longer matches the approved scenario",
        )

    # Simulation only: no external provider call and no real financial movement.
    execution_id = str(uuid4())
    simulated_at = now()
    providers["ledger"] = {
        **providers["ledger"],
        "status": "SUCCESS",
        "reference": providers["ledger"].get("reference") or "SIMULATED-LEDGER-REF",
        "simulated_repair": True,
        "simulated_execution_id": execution_id,
        "received_at": simulated_at,
    }
    tx.providers = providers

    result = {
        "mode": "SIMULATION_ONLY",
        "message": "Simulated ledger status changed from PENDING to SUCCESS.",
        "previous_ledger_status": "PENDING",
        "new_ledger_status": "SUCCESS",
        "gateway_status": gateway,
        "bank_status": bank,
        "real_money_moved": False,
        "external_provider_called": False,
    }
    execution = SimulatedExecution(
        execution_id=execution_id,
        approval_id=approval_id,
        transaction_id=tx.transaction_id,
        action=approval.requested_action,
        status="SIMULATED_SUCCESS",
        result=result,
    )
    db.add(execution)
    audit(db, tx.transaction_id, "SIMULATED_ACTION_EXECUTED", {
        "execution_id": execution_id,
        "approval_id": approval_id,
        "action": approval.requested_action,
        **result,
    })

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(SimulatedExecution).where(
                SimulatedExecution.approval_id == approval_id
            )
        )
        if existing is not None:
            return {
                "execution_id": existing.execution_id,
                "approval_id": approval_id,
                "transaction_id": existing.transaction_id,
                "status": existing.status,
                "result": existing.result,
                "idempotent_replay": True,
                "execution_mode": "SIMULATION_ONLY",
            }
        raise HTTPException(status_code=409, detail="Execution conflict; inspect audit trail")

    try:
        cache.delete("tx:" + tx.transaction_id)
    except redis.RedisError:
        pass

    return {
        "execution_id": execution_id,
        "approval_id": approval_id,
        "transaction_id": tx.transaction_id,
        "status": "SIMULATED_SUCCESS",
        "result": result,
        "idempotent_replay": False,
        "execution_mode": "SIMULATION_ONLY",
    }




@app.get("/executions")
def list_executions(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(SimulatedExecution).order_by(SimulatedExecution.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "execution_id": row.execution_id,
            "approval_id": row.approval_id,
            "transaction_id": row.transaction_id,
            "action": row.action,
            "status": row.status,
            "result": row.result,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "execution_mode": "SIMULATION_ONLY",
        }
        for row in rows
    ]

@app.get("/executions/{execution_id}")
def get_execution(execution_id: str, db: Session = Depends(get_db)):
    execution = db.get(SimulatedExecution, execution_id)
    if execution is None:
        raise HTTPException(status_code=404, detail="Execution not found")
    return {
        "execution_id": execution.execution_id,
        "approval_id": execution.approval_id,
        "transaction_id": execution.transaction_id,
        "action": execution.action,
        "status": execution.status,
        "result": execution.result,
        "created_at": execution.created_at.isoformat() if execution.created_at else None,
        "execution_mode": "SIMULATION_ONLY",
    }
