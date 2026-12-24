"""What the board deck and the SWOT still said without data behind it (follow-up to the #328/#329 fixes)."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.swot_agent import _extract_swot
from app.agents.cto.velocity_agent import _compute_velocity_metrics
from tests.test_agents.test_deck_swot_missing_data import CTO, PNL, base_forecast, deck, metric

NO_FINANCE = "Finansal veri yok (CFO verisi yok)."


# ── finance sentences without finance data ───────────────────────────────────

async def test_a_deck_without_a_cfo_result_says_there_is_no_finance_data():
    board = await deck(None, CTO)
    for slide in (2, 6):
        assert board["slides"][slide - 1]["narrative"] == NO_FINANCE


async def test_no_forecast_gets_no_verdict_on_the_trajectory():
    narrative = (await deck({"pnl": PNL}, CTO))["slides"][5]["narrative"]
    assert "12 aylık temel tahmin: veri yok." in narrative
    assert "stabil" not in narrative


async def test_a_forecast_with_a_measured_runway_keeps_its_verdict():
    forecast = {**base_forecast(500_000), "runway": {"status": "computed", "runway_months": 30, "basis": "known"}}
    assert "Finansal trajektori stabil." in (await deck({"pnl": PNL, "forecast": forecast}, CTO))["slides"][5]["narrative"]


# ── a velocity trend needs six sprints ───────────────────────────────────────

def sprints(*completed: float) -> list[dict[str, Any]]:
    return [{"sprint": f"S{i}", "planned": 30.0, "completed": c, "carryover": 0.0, "completion_rate": c / 30,
             "date": ""} for i, c in enumerate(completed)]


@pytest.mark.parametrize(("completed", "trend"), [
    pytest.param((30, 30, 30), None, id="three sprints: not computed"),
    pytest.param((0, 0, 30, 30, 30, 30), None, id="nothing to compare with"),
    pytest.param((30,) * 6, "flat", id="six flat sprints"),
])
def test_flat_is_only_said_of_a_computed_trend(completed, trend):
    assert _compute_velocity_metrics(sprints(*completed))["velocity_trend"] == trend


@pytest.mark.parametrize(("velocity", "said"), [
    pytest.param({"avg_velocity": 30, "sprints_analyzed": 3, "velocity_trend": None}, "Yeterli sprint yok (3/6)",
                 id="not computed"),
    pytest.param({"avg_velocity": 30, "sprints_analyzed": 3, "velocity_trend": "flat"}, "Yeterli sprint yok (3/6)",
                 id="stored before the fix"),
    pytest.param({"avg_velocity": 30, "sprints_analyzed": 6, "velocity_trend": None}, "Veri yok", id="six, no trend"),
])
async def test_the_deck_says_why_there_is_no_trend(velocity, said):
    board = await deck({"pnl": PNL}, {**CTO, "velocity": velocity})
    assert metric(board, 3, "Hız Trendi")["value"] == said


# ── no ratio of two different quantities, no comparison nobody made ──────────

async def test_the_forecast_carries_no_ratio_of_net_to_revenue():
    board = await deck({"pnl": PNL, "forecast": base_forecast(500_000)}, CTO)
    assert "sub" not in metric(board, 2, "12 Aylık Tahmin")


def test_a_margin_is_not_compared_with_a_sector_nobody_read():
    swot = _extract_swot({"net_margin": 0.2}, {}, None, None, None, None, None)
    assert swot["strengths"][0]["evidence"] == "Net marj 20.0%"
