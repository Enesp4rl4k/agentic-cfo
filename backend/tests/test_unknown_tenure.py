"""A departure whose length of service nobody wrote is not an early departure; it is counted on its own."""
from __future__ import annotations

import pytest

from app.agents.chro.attrition_agent import _compute_attrition_metrics, _parse_attrition_csv
from app.agents.chro.orchestrator import run_chro_pipeline
from app.agents.chro.survival import SurvivalAnalyzer
from tests.test_agents.test_chro_pipeline import COMPENSATION_CSV, HEADCOUNT_CSV

HEAD = "name,level,department,departure_date,tenure_months,reason,replaced\n"


def _csv(*tenures: str) -> str:
    return HEAD + "".join(f"P{i},mid,eng,2026-0{i + 1}-01,{t},voluntary,yes\n" for i, t in enumerate(tenures))


def metrics(*tenures: str) -> dict:
    return _compute_attrition_metrics(_parse_attrition_csv(_csv(*tenures)))


@pytest.mark.parametrize(("tenures", "early", "rate", "unknown", "average"), [
    (("", "", "", "24"), 0, 0.0, 3, 24),
    (("", "bilinmiyor", "3", "24"), 1, 0.5, 2, 13),
    (("0", "24"), 1, 0.5, 0, 12),                  # a written 0 is a known 0
    (("", ""), 0, None, 2, None),                  # nobody's service is known: no rate, not 0 %
    (("3", "4", "30"), 2, 0.667, 0, 12),
])
def test_the_rate_is_over_the_known_ones(tenures, early, rate, unknown, average):
    m = metrics(*tenures)
    assert (m["early_departures_count"], m["early_departure_rate"], m["unknown_tenure_count"], m["avg_tenure_months"]) == (
        early, rate, unknown, average)
    assert m["total_departures"] == len(tenures)


async def _run(*tenures: str) -> dict:
    return await run_chro_pipeline(HEADCOUNT_CSV, _csv(*tenures), COMPENSATION_CSV)


async def test_unknown_service_neither_alarms_nor_lowers_the_score():
    known, unknown = await _run("24", "24", "24", "24"), await _run("", "", "", "24")
    assert unknown["chro_summary"]["chro_health_score"] == known["chro_summary"]["chro_health_score"]
    assert not [a for a in unknown["attrition"]["alerts"] if a["level"] == "critical"]
    assert "3 kişinin çalışma süresi bilinmiyor" in unknown["attrition"]["narrative"]
    assert "bilinmiyor" not in known["attrition"]["narrative"]


async def test_nobodys_service_known_still_gives_a_summary():
    result = await _run("", "")
    assert result["attrition"]["early_departure_rate"] is None
    assert result["chro_summary"]["component_scores"]["attrition_health"] is None


def test_the_survival_curve_uses_the_written_service():
    """Every departure used to be 12 months long, whatever the file said."""
    departures = _parse_attrition_csv(_csv("3", "30", "48", ""))
    curve = SurvivalAnalyzer(employees=[], departures=departures).compute_full_analysis()
    assert curve["summary"]["total_analyzed"] == 3
    assert curve["summary"]["survival_at_12m_pct"] == pytest.approx(66.7, abs=0.1)
