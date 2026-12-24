# Countersign — Phase 5: Risk Engine

Adds deterministic, explainable and versioned risk assessment to the LangGraph workflow.

- Risk score and explainable reasons.
- Versioned policy: `countersign-risk-policy-v2`.
- Human approval for medium/high risk and ledger repair.
- ML predictions are advisory and cannot lower risk or authorize execution.
- New endpoint: `POST /risk-assess/{txid}`.
- Unit tests in `tests/test_risk_policy.py`.

Run with `docker compose up --build`, then open http://127.0.0.1:8000/docs.
Test with `GET /demo/scenario`, `POST /risk-assess/{txid}`,
`POST /investigate/{txid}`, and `GET /audit/{txid}`.

All payment execution remains simulated. The risk engine never moves money.
