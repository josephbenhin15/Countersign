# Phase 9 — React Operations Dashboard

## What was added
- React + TypeScript + Vite operations dashboard.
- Transaction list and detail drawer with gateway, bank, and ledger states.
- One-click AI investigation and deterministic risk assessment.
- Human approval queue with approve/reject decisions.
- Separate button to run the allowlisted simulated ledger repair after approval.
- Simulated execution history.
- Backend collection endpoints: `GET /transactions`, `GET /approvals`, `GET /executions`.
- CORS restricted to local dashboard development origins.
- Docker Compose frontend service at `http://localhost:3000`.

## Start
From the project root:

```bash
docker compose up --build
```

Open:
- Dashboard: http://localhost:3000
- API docs: http://localhost:8000/docs
- API readiness: http://localhost:8000/health/ready
- Prometheus metrics: http://localhost:8000/metrics

## Dashboard walkthrough
1. Click **Create demo exception**. It creates a synthetic INR 10,000 transaction with gateway SUCCESS, bank SUCCESS, and ledger PENDING, then reconciles it.
2. Open the transaction and run **AI investigation + risk assessment**.
3. Click **Request human approval**.
4. In Approvals, enter reviewer details and click **Approve**.
5. Click **Run simulation** as a separate action.
6. Confirm the simulated execution in Execution History.

## Safety boundary
This dashboard uses synthetic/local records. The execute endpoint only changes the local simulated ledger state after approval. It does not call banks, payment gateways, or move real money. AI findings are advisory; deterministic policy and human approval remain in control.
