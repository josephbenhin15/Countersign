from app.risk.policy import evaluate_risk


def test_ledger_repair_requires_human_approval():
    result = evaluate_risk(
        amount=10000, currency="INR", data_conflict=False,
        reconciliation_outcome="LEDGER_CREDIT_MISSING",
    )
    assert result["risk_level"] == "MEDIUM"
    assert result["human_approval_required"] is True
    assert result["automatic_execution_allowed"] is False
