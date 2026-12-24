from app.risk.policy import evaluate_risk


def test_data_conflict_requires_human_review():
    result = evaluate_risk(
        amount=1000,
        currency="INR",
        data_conflict=True,
        reconciliation_outcome="ESCALATE",
    )
    assert result["risk_level"] == "HIGH"
    assert result["decision"] == "HUMAN_REVIEW_REQUIRED"
    assert result["automatic_execution_allowed"] is False


def test_ml_prediction_is_never_authority():
    result = evaluate_risk(
        amount=1000,
        currency="INR",
        data_conflict=False,
        reconciliation_outcome="CONSISTENT_SUCCESS",
        ml_prediction={"failure_probability": 0.99},
    )
    assert result["ml_context"]["received"] is True
    assert result["ml_context"]["used_as_authority"] is False
    assert result["automatic_execution_allowed"] is False


def test_ledger_repair_is_only_recommended_for_approval():
    result = evaluate_risk(
        amount=10000,
        currency="INR",
        data_conflict=False,
        reconciliation_outcome="LEDGER_CREDIT_MISSING",
    )
    assert result["recommended_action"] == "PREPARE_LEDGER_REPAIR_FOR_APPROVAL"
    assert result["human_approval_required"] is True
    assert result["execution_status"] == "NOT_EXECUTED"


def test_consistent_success_does_not_authorize_execution():
    result = evaluate_risk(
        amount=500,
        currency="INR",
        data_conflict=False,
        reconciliation_outcome="CONSISTENT_SUCCESS",
    )
    assert result["recommended_action"] == "CLOSE_CASE"
    assert result["automatic_execution_allowed"] is False
