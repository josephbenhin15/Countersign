from __future__ import annotations

from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from app.risk.policy import evaluate_risk


class InvestigationState(TypedDict, total=False):
    transaction: dict[str, Any]
    supplied_prediction: dict[str, Any] | None
    investigation_id: str
    evidence_summary: dict[str, Any]
    reconciliation: dict[str, Any]
    failure_analysis: dict[str, Any]
    risk_assessment: dict[str, Any]
    resolution: dict[str, Any]
    next_step: str


def investigator_agent(state: InvestigationState) -> dict:
    tx = state["transaction"]
    providers = tx.get("providers") or {}
    provider_summary = {
        name: {
            "status": event.get("status", "UNKNOWN"),
            "reference": event.get("reference"),
            "event_id": event.get("event_id"),
        }
        for name, event in providers.items()
    }
    return {"evidence_summary": {
        "transaction_id": tx["transaction_id"],
        "amount": float(tx["amount"]),
        "currency": tx["currency"],
        "data_conflict": bool(tx.get("data_conflict", False)),
        "providers": provider_summary,
        "providers_present": sorted(providers),
        "providers_missing": sorted({"gateway", "bank", "ledger"} - set(providers)),
    }}


def reconciliation_agent(state: InvestigationState) -> dict:
    evidence = state["evidence_summary"]
    providers = evidence["providers"]
    missing = evidence["providers_missing"]
    statuses = {name: item["status"] for name, item in providers.items()}

    if evidence["data_conflict"]:
        outcome, reason = "ESCALATE", "Amount or currency conflict exists in ingested events."
    elif missing:
        outcome, reason = "WAIT", "Required provider evidence is missing: " + ", ".join(missing)
    elif statuses.get("gateway") == "SUCCESS" and statuses.get("bank") == "SUCCESS" and statuses.get("ledger") == "PENDING":
        outcome, reason = "LEDGER_CREDIT_MISSING", "Gateway and bank report success while the internal ledger remains pending."
    elif "FAILED" in statuses.values():
        outcome, reason = "ESCALATE", "At least one payment source reports failure; do not infer settlement."
    elif all(statuses.get(name) == "SUCCESS" for name in ("gateway", "bank", "ledger")):
        outcome, reason = "CONSISTENT_SUCCESS", "All three required providers report success."
    else:
        outcome, reason = "ESCALATE", "Provider states disagree or are not safely classifiable."

    return {"reconciliation": {
        "outcome": outcome,
        "reason": reason,
        "provider_statuses": statuses,
        "missing_providers": missing,
    }}


def failure_analysis_agent(state: InvestigationState) -> dict:
    reconciliation = state["reconciliation"]
    prediction = state.get("supplied_prediction")
    outcome = reconciliation["outcome"]
    rule_based = {
        "LEDGER_CREDIT_MISSING": "ledger_update_delay_or_failure",
        "WAIT": "insufficient_provider_evidence",
        "CONSISTENT_SUCCESS": "no_failure_detected",
        "ESCALATE": "provider_conflict_or_reported_failure",
    }.get(outcome, "unclassified_exception")
    # ML output is accepted only as advisory context; it never overrides provider evidence.
    return {"failure_analysis": {
        "rule_based_hypothesis": rule_based,
        "ml_prediction": prediction,
        "ml_prediction_used_as_authority": False,
        "confidence_note": "Hypothesis is based on available event evidence; verify against provider records.",
    }}


def risk_agent(state: InvestigationState) -> dict:
    evidence = state["evidence_summary"]
    reconciliation = state["reconciliation"]
    assessment = evaluate_risk(
        amount=evidence["amount"],
        currency=evidence["currency"],
        data_conflict=evidence["data_conflict"],
        reconciliation_outcome=reconciliation["outcome"],
        missing_providers=evidence["providers_missing"],
        ml_prediction=state.get("supplied_prediction"),
    )
    return {"risk_assessment": assessment}



def route_after_risk(state: InvestigationState) -> str:
    if state["risk_assessment"]["human_approval_required"]:
        return "human_review_node"
    return "resolution_node"



def resolution_agent(state: InvestigationState) -> dict:
    outcome = state["reconciliation"]["outcome"]
    actions = {
        "CONSISTENT_SUCCESS": ("CLOSE_CASE", "No corrective action required; retain audit evidence."),
        "LEDGER_CREDIT_MISSING": ("PREPARE_LEDGER_REPAIR_FOR_APPROVAL", "Prepare a simulated ledger repair and require an authorized approval."),
        "WAIT": ("WAIT_FOR_PROVIDER_EVIDENCE", "Do not change balances; wait for missing provider events."),
        "ESCALATE": ("ESCALATE_TO_OPERATIONS", "Do not execute a financial action; send the case to operations."),
    }
    action, explanation = actions[outcome]
    return {"resolution": {
        "recommended_action": action,
        "explanation": explanation,
        "requires_human_approval": action == "PREPARE_LEDGER_REPAIR_FOR_APPROVAL",
        "execution_status": "NOT_EXECUTED",
    }, "next_step": "CASE_RECOMMENDATION"}


def human_review_agent(state: InvestigationState) -> dict:
    outcome = state["reconciliation"]["outcome"]
    risk = state.get("risk_assessment", {})
    action = risk.get("recommended_action", "REQUEST_HUMAN_REVIEW")
    if outcome == "WAIT":
        action = "WAIT_FOR_PROVIDER_EVIDENCE"
    return {"resolution": {
        "recommended_action": action,
        "explanation": (
            "Risk policy requires a human decision before any corrective action. "
            "No payment or ledger balance was changed."
        ),
        "requires_human_approval": True,
        "execution_status": "NOT_EXECUTED",
    }, "next_step": "HUMAN_REVIEW_REQUIRED"}


def build_investigation_graph():
    graph = StateGraph(InvestigationState)
    graph.add_node("investigator_node", investigator_agent)
    graph.add_node("reconciliation_node", reconciliation_agent)
    graph.add_node("failure_analysis_node", failure_analysis_agent)
    graph.add_node("risk_assessment_node", risk_agent)
    graph.add_node("resolution_node", resolution_agent)
    graph.add_node("human_review_node", human_review_agent)

    graph.add_edge(START, "investigator_node")
    graph.add_edge("investigator_node", "reconciliation_node")
    graph.add_edge("reconciliation_node", "failure_analysis_node")
    graph.add_edge("failure_analysis_node", "risk_assessment_node")
    graph.add_conditional_edges("risk_assessment_node", route_after_risk, {
        "resolution_node": "resolution_node",
        "human_review_node": "human_review_node",
    })
    graph.add_edge("resolution_node", END)
    graph.add_edge("human_review_node", END)
    return graph.compile()


investigation_graph = build_investigation_graph()


def investigate_transaction(transaction: dict, prediction: dict | None = None) -> dict:
    result = investigation_graph.invoke({
        "transaction": transaction,
        "supplied_prediction": prediction,
        "investigation_id": str(uuid4()),
    })
    return {
        "investigation_id": result["investigation_id"],
        "transaction_id": transaction["transaction_id"],
        "evidence_summary": result["evidence_summary"],
        "reconciliation": result["reconciliation"],
        "failure_analysis": result["failure_analysis"],
        "risk_assessment": result["risk_assessment"],
        "resolution": result["resolution"],
        "next_step": result["next_step"],
        "execution_status": "NOT_EXECUTED",
    }
