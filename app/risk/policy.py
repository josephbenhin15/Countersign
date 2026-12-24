from __future__ import annotations
from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class RiskPolicy:
    version: str = "countersign-risk-policy-v2"
    high_value_inr: float = 100_000.0
    medium_value_inr: float = 25_000.0

DEFAULT_POLICY = RiskPolicy()

def evaluate_risk(*, amount: float, currency: str, data_conflict: bool,
                  reconciliation_outcome: str, missing_providers: list[str] | None = None,
                  ml_prediction: dict[str, Any] | None = None,
                  policy: RiskPolicy = DEFAULT_POLICY) -> dict[str, Any]:
    """Deterministic scoring; ML is advisory and never authorizes execution."""
    reasons: list[str] = []
    score = 0

    if data_conflict:
        score += 60
        reasons.append("transaction_data_conflict")

    if reconciliation_outcome == "ESCALATE":
        score += 45
        reasons.append("provider_conflict_or_failure")
    elif reconciliation_outcome == "WAIT":
        score += 25
        reasons.append("incomplete_provider_evidence")
    elif reconciliation_outcome == "LEDGER_CREDIT_MISSING":
        score += 35
        reasons.append("ledger_credit_missing")

    missing = sorted(missing_providers or [])
    if missing:
        score += min(15 * len(missing), 30)
        reasons.append("missing_providers:" + ",".join(missing))

    currency = currency.upper()
    if currency != "INR":
        score += 20
        reasons.append("non_inr_transaction_requires_review")
    elif amount >= policy.high_value_inr:
        score += 35
        reasons.append("high_value_transaction")
    elif amount >= policy.medium_value_inr:
        score += 15
        reasons.append("elevated_value_transaction")

    score = min(score, 100)
    if score >= 60:
        level, decision = "HIGH", "HUMAN_REVIEW_REQUIRED"
    elif score >= 20:
        level, decision = "MEDIUM", "HUMAN_REVIEW_REQUIRED"
    else:
        level, decision = "LOW", "ELIGIBLE_FOR_POLICY_CHECK"

    if reconciliation_outcome == "LEDGER_CREDIT_MISSING":
        action = "PREPARE_LEDGER_REPAIR_FOR_APPROVAL"
    elif reconciliation_outcome == "WAIT":
        action = "WAIT_FOR_PROVIDER_EVIDENCE"
    elif reconciliation_outcome == "ESCALATE":
        action = "ESCALATE_TO_OPERATIONS"
    elif reconciliation_outcome == "CONSISTENT_SUCCESS":
        action = "CLOSE_CASE"
    else:
        action = "NO_AUTOMATIC_FINANCIAL_ACTION"

    return {
        "risk_score": score,
        "risk_level": level,
        "risk_reasons": reasons,
        "policy_version": policy.version,
        "decision": decision,
        "recommended_action": action,
        "automatic_execution_allowed": False,
        "human_approval_required": decision == "HUMAN_REVIEW_REQUIRED" or action == "PREPARE_LEDGER_REPAIR_FOR_APPROVAL",
        "ml_context": {
            "received": ml_prediction is not None,
            "used_as_authority": False,
            "note": "ML output is advisory only and cannot lower risk or override provider evidence."
        },
        "execution_status": "NOT_EXECUTED",
    }
