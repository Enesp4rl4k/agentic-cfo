"""The base scenario grows by a fixed 1 % a month: an assumption, not the company's trend."""
from __future__ import annotations

from app.agents.forecast_agent import _build_scenario_explanation, _compute_scenarios
from app.services.llm_structured import _forecast_narrative_template

SERIES = [{"month": f"2026-0{m}", "in": 100_000_00, "out": 60_000_00, "net": 40_000_00} for m in range(1, 5)]


def test_the_base_scenario_says_its_assumption():
    scenarios = _compute_scenarios({"monthly_series": SERIES}, {}, None)  # type: ignore[arg-type]
    text = _build_scenario_explanation(scenarios, None)["base"]
    assert "Varsayım: gelir ve gider aylık %1 artar" in text and "trend" not in text


def test_the_fallback_text_makes_no_claim_of_a_trend():
    text = _forecast_narrative_template({"scenarios": {"base": {"twelve_month_net": 5_000_000_00}}}).summary
    assert "trend" not in text and "varsayım" in text
