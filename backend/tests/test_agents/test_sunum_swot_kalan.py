"""What the board deck and the SWOT still said without data behind it (follow-up to the #328/#329 fixes)."""
from __future__ import annotations

from tests.test_agents.test_deck_swot_missing_data import CTO, PNL, base_forecast, deck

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
