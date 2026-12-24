# Countersign — Phase 4: LangGraph Investigation Workflow

Phase 4 adds a multi-agent investigation workflow orchestrated by LangGraph. It builds on the Phase 3 API, PostgreSQL/Redis persistence, and advisory ML prediction endpoint.

## Agents

1. **Investigator** — normalizes transaction and provider evidence into a compact case summary.
2. **Reconciliation** — applies explicit rules to gateway, bank, and ledger states.
3. **Failure Analysis** — forms a rule-based failure hypothesis and can attach an optional ML prediction as advisory context.
4. **Risk Assessment** — applies versioned demo policies and determines whether human review is mandatory.
5. **Resolution** — recommends a safe next step. Medium/high-risk cases are routed to the Human Review node.

These are tool-driven domain agents with deterministic behavior in this phase. LangGraph controls state passing and conditional routing. The ML model is not allowed to override payment evidence or authorize actions. No real payment, refund, ledger mutation, or bank API call is executed.

## Run

Use Python 3.12 and Docker Desktop.

```bash
docker compose up --build
```

Open `http://127.0.0.1:8000/docs`.

## Try the investigation

1. Create a sample transaction:

```bash
curl http://127.0.0.1:8000/demo/scenario
```

2. Copy the returned `transaction_id`, then call:

```bash
curl -X POST http://127.0.0.1:8000/investigate/YOUR_TRANSACTION_ID \
  -H 'Content-Type: application/json' \
  -d '{}'
```

3. Inspect the audit trail:

```bash
curl http://127.0.0.1:8000/audit/YOUR_TRANSACTION_ID
```

Expected demo path: gateway SUCCESS + bank SUCCESS + ledger PENDING → `LEDGER_CREDIT_MISSING` → risk assessment → human review / `REQUEST_HUMAN_REVIEW`. The system must not automatically credit the ledger.

## Optional advisory prediction

The endpoint accepts an optional prediction object for analysis context:

```json
{
  "prediction": {
    "predicted_failure_type": "ledger_delay",
    "model_probability": 0.82,
    "model_version": "countersign-rf-v1"
  }
}
```

This is illustrative input. The investigation workflow does not treat it as an authority and does not validate that it came from the local model. Later integration will call the predictor internally using persisted feature records.

## Important limitations

- Risk thresholds are demo policy, not calibrated financial controls.
- Agents are deterministic and evidence-grounded; LLM reasoning, prompt-injection defenses, tool permissions, and model tracing are later integration work.
- `Base.metadata.create_all()` does not migrate existing database tables; this phase adds no database columns.
- No real money movement or provider integrations are implemented.
