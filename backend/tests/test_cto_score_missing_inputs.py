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
