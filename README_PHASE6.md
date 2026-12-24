# Countersign — Phase 6: Human Approval Workflow

Phase 6 adds a persistent human approval workflow for sensitive exception-resolution actions.

## New endpoints
- `POST /approvals/{txid}` — create a pending approval request.
- `GET /approvals/{approval_id}` — inspect the request and decision.
- `POST /approvals/{approval_id}/decision` — approve or reject a pending request.

## Example flow
1. Create a demo transaction with `GET /demo/scenario`.
2. Assess risk with `POST /risk-assess/{txid}`.
3. Create approval using `POST /approvals/{txid}` with:
   `{"requested_action":"PREPARE_LEDGER_REPAIR_FOR_APPROVAL","requested_by":"operations"}`
4. Record a decision with `POST /approvals/{approval_id}/decision`:
   `{"decision":"APPROVE","reviewer":"reviewer-001","reason":"Verified gateway and bank evidence."}`
5. Inspect the audit log with `GET /audit/{txid}`.

Approval records authorization only. No payment, balance, or ledger mutation is performed.
All execution remains simulated and must be implemented as a separate, guarded phase.
