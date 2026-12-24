# Phase 10 — Reliability, Safety & Integration Hardening

## What this phase fixes and adds
- Corrected the Prometheus dependency line in `requirements.txt` (removed accidental literal `\\n`).
- Added pip timeout and retry settings to the API Docker build to tolerate slow package downloads.
- Added the Docker Compose React frontend service on port `3000`.
- Configured backend CORS for the dashboard origins.
- Fixed the dashboard demo button to use `GET /demo/scenario`, matching the backend route.
- Added deterministic risk-policy regression tests for conflicts, ML advisory boundaries, approval gating, and successful reconciliation.

## Start the complete stack

```bash
docker compose up --build
```

Open:
- Dashboard: http://localhost:3000
- API docs: http://localhost:8000/docs
- Readiness: http://localhost:8000/health/ready
- Metrics: http://localhost:8000/metrics

## Run policy regression tests locally

```bash
source .venv/bin/activate
pytest -q tests/test_risk_policy.py tests/test_risk_policy_regression.py
```

## Dashboard acceptance flow
1. Click **Create demo exception**. The dashboard calls the GET demo endpoint, then reconciliation.
2. Inspect the transaction and run investigation + risk assessment.
3. Request human approval.
4. Approve or reject in the approval queue.
5. For an approved request, run the simulation as a separate action.
6. Confirm the record appears in execution history.

## Safety boundary
Risk evaluation is deterministic. ML output is advisory and cannot authorize or execute a financial action. Human approval is required for the simulated ledger repair. This project does not connect to banks or payment gateways and does not move real funds.
