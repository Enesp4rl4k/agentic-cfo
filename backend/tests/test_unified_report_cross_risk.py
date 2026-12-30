"""The unified report (JSON and PDF) counts cross-domain risks only when somebody assessed them."""
from __future__ import annotations

from typing import Any

import pytest

from app.services.unified_report import _build_unified_html, build_unified_report

FIN = {"revenue_cents": 100}
TECH = {"overall_health_score": 4.0, "score_scale": "risk_0_10"}
RISK = {"title": "Nakit ve altyapı", "severity": "high"}


def report(ceo: dict[str, Any] | None) -> dict[str, Any]:
    return build_unified_report({"last_cfo_result": {"pnl": {"revenue": 1}}, "last_ceo_result": ceo})


def kpi(built: dict[str, Any]) -> str:
    after = _build_unified_html(built).split("Cross Risk</div>")[1]
    return after.split('kpi-value">')[1].split("<")[0]


@pytest.mark.parametrize("ceo", [
    pytest.param(None, id="no CEO result"),
    pytest.param({"decision_brief": {"headline": "x"}}, id="a CEO result without a synthesis"),
    pytest.param({"financial_summary": FIN, "tech_summary": {}, "cross_risks": []}, id="one domain only"),
    pytest.param({"financial_summary": FIN, "tech_summary": {"overall_health_score": None}, "cross_risks": []},
                 id="the second domain read nothing"),
])
def test_risks_nobody_assessed_are_not_zero(ceo):
    built = report(ceo)
    assert built["executive_summary"].get("cross_risk_count") is None
    assert kpi(built) == "Değerlendirilmedi"
    if ceo:
        assert built["sections"][-1]["cross_risks"] is None


@pytest.mark.parametrize("risks", [[], [RISK]])
def test_assessed_risks_are_counted_zero_included(risks):
    built = report({"financial_summary": FIN, "tech_summary": TECH, "cross_risks": risks})
    assert built["executive_summary"]["cross_risk_count"] == len(risks)
    assert built["sections"][-1]["cross_risks"] == risks
    assert kpi(built) == str(len(risks))
