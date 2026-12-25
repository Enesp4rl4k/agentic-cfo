"""An amount called monthly is a month's: a period total is divided by the months of the report, or is not monthly."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.synthesis_agent import _condense_financial_summary, _detect_cross_risks

SERIES = [{"month": f"2026-0{m}", "in": 200_000_00, "out": out, "net": 0} for m, out in ((1, 90_000_00), (2, 110_000_00), (3, 100_000_00))]


def _summary(series: list[dict[str, Any]]) -> dict[str, Any]:
    return _condense_financial_summary({  # type: ignore[arg-type]
        "pnl": {"revenue": 600_000_00, "net_income": 300_000_00, "net_margin": 0.5}, "cashflow": {"monthly_series": series}})


def _churn_risk(fin: dict[str, Any]) -> dict[str, Any]:
    risks = _detect_cross_risks(fin, {}, {"churn_rate": 0.10})
    return next(r for r in risks if r["risk_id"] == "cross-cmo-high-churn")


def test_the_churn_loss_is_a_months_share_of_a_quarters_revenue():
    """600 000 over three months, 10 % a month: 20 000 a month. It read 60 000/month."""
    risk = _churn_risk(_summary(SERIES))
    assert risk["financial_impact_cents"] == 20_000_00 and risk["financial_impact_basis"].startswith("aylık")
    assert "20,000" in risk["recommended_action"] and "60,000" not in risk["recommended_action"]


def test_unknown_months_no_monthly_amount():
    fin = _summary([])
    risk = _churn_risk(fin)
    assert fin["monthly_burn_cents"] is None and fin["months_observed"] is None
    assert risk["financial_impact_cents"] == 0 and "ay sayısı bilinmiyor" in risk["recommended_action"]


def test_the_monthly_expense_is_the_average_of_the_months():
    fin = _summary(SERIES)
    assert (fin["monthly_burn_cents"], fin["months_observed"]) == (100_000_00, 3)


@pytest.mark.parametrize("series", [[], SERIES])
async def test_the_deck_stands_with_and_without_months(series):
    from app.agents.ceo.board_deck_agent import run_board_deck_agent
    from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG

    result = await run_board_deck_agent({"job_id": "j", "financial_summary": _summary(series)}, DEFAULT_CEO_RUN_CONFIG)
    shown = {m["label"]: m["value"] for m in result.patch["board_deck"]["slides"][5]["key_metrics"]}
    assert shown["Aylık Kullanım"] == ("100K" if series else "—")
