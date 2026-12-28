"""Were the cross-domain risks assessed at all? An empty list alone does not say."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.tech_risk import tech_score


def assessed_cross_risks(state: Mapping[str, Any]) -> list[dict[str, Any]] | None:
    """
    `state["cross_risks"]`, or None when nobody could have found any.

    An empty list is a real "no risk" only if a rule of `synthesis_agent._detect_cross_risks` had data to look at.
    Each of them reads two domains: finance with another one, or compliance with operations.
    """
    risks: list[dict[str, Any]] | None = state.get("cross_risks")
    if risks or risks is None:
        return risks or None

    def measured(summary_key: str, score_key: str) -> bool:
        # A domain that ran and read nothing carries its overall score as null.
        return (state.get(summary_key) or {}).get(score_key) is not None

    compliance = measured("compliance_summary", "overall_health_score")
    ops = measured("ops_summary", "overall_ops_score")
    beside_finance = (
        compliance
        or ops
        or tech_score(state.get("tech_summary")) is not None   # a score of unknown scale measures nothing
        or measured("marketing_summary", "overall_marketing_score")
        or measured("risk_summary", "enterprise_risk_score")
        or measured("audit_summary_condensed", "audit_health_score")
    )
    if (state.get("financial_summary") and beside_finance) or (compliance and ops):
        return risks
    return None
