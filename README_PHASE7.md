# Countersign — Phase 7: Guarded Simulated Resolution

Phase 7 adds a guarded, idempotent simulated execution step after a human approval.

## New endpoints
- `POST /approvals/{approval_id}/execute` — execute an allowlisted simulated ledger repair after approval.
- `GET /executions/{execution_id}` — retrieve the execution record.

## Safety checks
- Approval must exist and be `APPROVED`.
- Only `PREPARE_LEDGER_REPAIR_FOR_APPROVAL` is supported.
- Transaction must have no data conflict.
- Gateway and bank must still be `SUCCESS`.
- Ledger must still be `PENDING`.
- One execution per approval is enforced by a database unique constraint.
- Execution is recorded in an immutable-style audit event and a dedicated execution table.

## End-to-end test
1. `GET /demo/scenario`
2. `POST /approvals/{txid}` with:
   `{"requested_action":"PREPARE_LEDGER_REPAIR_FOR_APPROVAL","requested_by":"operations"}`
3. `POST /approvals/{approval_id}/decision` with:
   `{"decision":"APPROVE","reviewer":"reviewer-001","reason":"Verified gateway and bank evidence."}`
4. `POST /approvals/{approval_id}/execute`
5. Repeat step 4: response should say `idempotent_replay: true`.
6. `GET /executions/{execution_id}`
7. `GET /transactions/{txid}` and `GET /audit/{txid}`.

All effects are confined to the local simulated database. This does not connect to a payment gateway, bank, or real-money ledger.
