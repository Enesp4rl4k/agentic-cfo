"""The unified report shows the velocity trend the CTO analysis computed, or why there is none."""
from __future__ import annotations

import pytest

from app.agents.cto.orchestrator import run_cto_pipeline
from app.services.unified_report import build_unified_report


def sprints(points) -> str:
    return "sprint,planned,completed\n" + "".join(f"S{i},{p},{p}\n" for i, p in enumerate(points))


@pytest.mark.parametrize(("points", "shown"), [
    (range(20, 32, 2), "Artıyor"), (range(32, 20, -2), "Düşüyor"), ([20] * 6, "Yatay"),
    ([20, 25, 30, 35, 40], "Yeterli sprint yok (5/6)"),
])
async def test_the_computed_trend_is_shown(points, shown):
    cto = await run_cto_pipeline(job_id="j", sprint_csv=sprints(points))
    built = build_unified_report({"last_cto_result": dict(cto)})
    assert _cto(built)["metrics"]["velocity_trend"] == shown


async def test_no_sprint_data_shows_no_trend():
    built = build_unified_report({"last_cto_result": {"cto_summary": {"overall_health_score": 3.0}}})
    assert _cto(built)["metrics"]["velocity_trend"] == "—"


def _cto(built: dict) -> dict:
    return next(s for s in built["sections"] if s["section"].startswith("CTO"))
