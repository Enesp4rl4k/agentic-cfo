"""One runway per company: the radar's. A stored forecast's base scenario no longer speaks for it (finding: nakit ömrü).

The scenario field `runway_months` counts down inside the 12-month projection and is None for any cash that
outlasts it; the screens read that as "not computed" beside a radar that said 21,8 months. The runway a report
or an agent says is the measured block's own (`compute_runway`, the radar's formula).
"""
from __future__ import annotations

from app.services.runway import compute_runway
from app.services.runway_display import runway_for_display

OPENING = {
    "balance_cents": 116_500_00, "as_of": "2026-03-31", "age_days": 3, "stale": False, "stale_after_days": 35,
    "filename": "ekstre.pdf", "basis": "known", "basis_note": None, "accounts": [], "excluded": [],
}
SERIES = [
    {"month": "2026-01", "in": 38_000_00, "out": 0, "net": 38_000_00, "complete": True},
    {"month": "2026-02", "in": 0, "out": 42_000_00, "net": -42_000_00, "complete": True},
    {"month": "2026-03", "in": 0, "out": 12_000_00, "net": -12_000_00, "complete": True},
]


def _forecast(opening):
    block = compute_runway(opening, {"monthly_series": SERIES}, "TRY")
    # the base scenario's countdown found no month below zero inside 12 months: None
    return {"runway": block, "scenarios": {"base": {"runway_months": None}}}, block


def test_the_base_scenarios_none_does_not_hide_the_measured_runway():
    forecast, block = _forecast(OPENING)
    assert block["runway_months"] == 21.8
    view = runway_for_display(forecast)
    assert view.months == block["runway_months"] == 21.8
    assert view.basis in ("known", "assumed")


def test_a_scenario_figure_that_disagrees_with_the_block_is_not_said():
    forecast, block = _forecast(OPENING)
    forecast["scenarios"]["base"]["runway_months"] = 9
    assert runway_for_display(forecast).months == block["runway_months"]


def test_no_basis_is_unknown_everywhere():
    forecast, block = _forecast(None)
    assert block["status"] == "no_balance" and block["runway_months"] is None
    forecast["scenarios"]["base"]["runway_months"] = 9  # a number the block does not stand behind
    view = runway_for_display(forecast)
    assert view.months is None and view.basis == "unknown"


def test_an_older_stored_forecast_without_the_blocks_months_keeps_what_it_stored():
    forecast, block = _forecast(OPENING)
    del block["runway_months"]
    forecast["scenarios"]["base"]["runway_months"] = 20
    assert runway_for_display(forecast).months == 20
