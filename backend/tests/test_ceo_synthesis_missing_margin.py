"""A margin nobody computed is missing in the CEO synthesis, not 0: no thin-margin risk is built on it."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.strategic_priorities_agent import _build_priorities_from_risks
from app.agents.ceo.synthesis_agent import _condense_financial_summary, _detect_cross_risks

MARGIN_RISKS = {"cross-velocity-margin", "cross-coo-burnout-margin", "cross-risk-kri-margin"}
TECH = {"velocity_trend": "down"}
OPS = {"avg_utilization_rate": 1.2}
RISK = {"kri_red_count": 2}
NOT_COMPUTED = [
    pytest.param({}, id="no result"),
    pytest.param({"revenue": 100_000_00, "net_margin": None, "gross_margin": None}, id="margin not computed"),
    pytest.param({"revenue": 0, "net_income": -50_000_00, "net_margin": 0.0, "gross_margin": 0.0}, id="no revenue"),
]


def _fin(pnl: dict[str, Any]) -> dict[str, Any]:
    return _condense_financial_summary({"pnl": pnl})  # type: ignore[typeddict-item, arg-type]


def _margin_risks(fin: dict[str, Any]) -> set[str]:
    return {r["risk_id"] for r in _detect_cross_risks(fin, TECH, ops=OPS, risk=RISK)} & MARGIN_RISKS


@pytest.mark.parametrize("pnl", NOT_COMPUTED)
def test_the_summary_carries_no_margin(pnl: dict[str, Any]) -> None:
    fin = _fin(pnl)
    assert fin["net_margin"] is None and fin["gross_margin"] is None
    assert {"net_margin", "gross_margin"} <= set(fin["figures_not_computed"])


@pytest.mark.parametrize("pnl", NOT_COMPUTED)
def test_no_risk_rests_on_a_missing_margin(pnl: dict[str, Any]) -> None:
    assert _margin_risks(_fin(pnl)) == set()


def test_without_any_finance_there_is_no_margin_risk() -> None:
    assert _margin_risks({}) == set()


def test_a_measured_zero_margin_is_still_thin() -> None:
    fin = _fin({"revenue": 100_000_00, "net_income": 0, "net_margin": 0.0, "gross_margin": 0.0})
    assert fin["net_margin"] == 0.0 and _margin_risks(fin) == MARGIN_RISKS


@pytest.mark.parametrize("pnl", NOT_COMPUTED)
def test_priorities_accept_a_missing_margin(pnl: dict[str, Any]) -> None:
    titles = [p["title"] for p in _build_priorities_from_risks([], _fin(pnl), {})]
    assert not any("profitability" in t for t in titles)
