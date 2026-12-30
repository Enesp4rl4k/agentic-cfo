"""What was not measured neither lowers nor raises the CTO risk score (0 good, 10 bad), and the summary names it."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.cto.orchestrator import node_cto_summary


async def summary(**sections: dict[str, Any]) -> dict[str, Any]:
    state = {"job_id": "j", "logs": [], "min_confidence": 1.0, **sections}
    return dict((await node_cto_summary(state, {}))["cto_summary"])  # type: ignore[arg-type]


def velocity(predictability: float, trend: str | None, sprints: int = 6) -> dict[str, Any]:
    return {"predictability_score": predictability, "velocity_trend": trend, "sprints_analyzed": sprints}


@pytest.mark.parametrize(("trend", "score"), [("up", 1.0), ("flat", 2.0), ("down", 4.0)])
async def test_a_computed_trend_scores_as_before(trend, score):
    result = await summary(velocity=velocity(0.8, trend))
    assert result["component_scores"]["velocity"] == score
    assert "velocity_trend" not in result["missing_inputs"]


@pytest.mark.parametrize(("predictability", "score"), [(1.0, 0.0), (0.8, 1.6), (0.0, 8.0)])
async def test_an_unknown_trend_leaves_the_measured_part_on_the_same_scale(predictability, score):
    result = await summary(velocity=velocity(predictability, None, 5))
    assert result["component_scores"]["velocity"] == score
    assert "velocity_trend" in result["missing_inputs"]


async def test_the_summary_names_what_it_did_not_have():
    infra = {"total_cost_cents": 100, "waste_estimate_cents": 0, "mom_change_pct": None}
    result = await summary(infra=infra, incidents={"mttr_hours": None, "sla_breach_pct": 0})
    assert result["missing_inputs"] == ["infra_mom", "tech_debt", "mttr", "velocity"]


async def test_nothing_is_missing_when_everything_was_measured():
    result = await summary(
        infra={"total_cost_cents": 100, "waste_estimate_cents": 0, "mom_change_pct": 0.0}, tech_debt={"debt_score": 2.0},
        incidents={"mttr_hours": 0.0, "sla_breach_pct": 0}, velocity=velocity(0.8, "flat"),
    )
    assert result["missing_inputs"] == []


# ── An unknown monthly change, an unknown recovery time ───────────────────────

def infra(mom: float | None, waste: int = 20) -> dict[str, Any]:
    return {"total_cost_cents": 100, "waste_estimate_cents": waste, "mom_change_pct": mom}


@pytest.mark.parametrize(("mom", "waste", "score"), [(0.0, 20, 4.0), (30.0, 20, 7.0), (None, 20, 8.0), (None, 0, 0.0),
                                                     (None, 40, 10.0)])
async def test_an_unknown_monthly_change_is_not_the_best_change(mom, waste, score):
    """The waste part gives what it is worth and fills the scale alone, as the velocity part does without a trend."""
    assert (await summary(infra=infra(mom, waste)))["component_scores"]["infra"] == score


INCIDENTS = "id,title,severity,service,started_at,resolved_at\n"


async def _incidents(*rows: str) -> dict[str, Any]:
    from app.agents.cto.incident_agent import (
        _build_incident_alerts,
        _compute_incident_metrics,
        _parse_incident_csv,
    )

    found = _compute_incident_metrics(_parse_incident_csv(INCIDENTS + "\n".join(rows)))
    return {**found, "alerts": _build_incident_alerts(found)}


OPEN = "1,A,critical,api,2026-05-01 10:00,"
SLOW = "2,B,critical,api,2026-05-02 10:00,2026-05-02 20:00"


async def test_incidents_nobody_closed_leave_the_score_to_the_measured_parts():
    unknown = await _incidents(OPEN, OPEN)
    assert unknown["sla_breach_pct"] is None
    result = await summary(tech_debt={"debt_score": 6.0}, incidents=unknown)
    assert "incidents" not in result["component_scores"]
    assert result["overall_health_score"] == 6.0          # was (6.0 + 0.0) / 2 = 3.0
    assert "mttr" in result["missing_inputs"]


async def test_the_breach_rate_is_over_the_closed_incidents():
    assert (await _incidents(OPEN, SLOW))["sla_breach_pct"] == 100.0
