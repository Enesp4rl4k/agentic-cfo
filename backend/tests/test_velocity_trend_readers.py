"""No reader repeats a sprint trend that was never computed.

A result stored before the agent stopped answering "flat" for fewer than six sprints still holds that word, so every
reader of the stored field goes through `services/velocity_trend`, not only the board deck and the unified report.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

from app.agents.chat_agent import _build_executive_context
from app.models.canonical_eng_signal import CanonicalEngSignal
from app.services.agent_context_bridge import enrich_state
from app.services.company_context import CompanyContext, save_company_context
from app.services.eng_signals import summarize_eng_signals
from app.services.semantic.projectors import project_from_cto
from tests.api_helpers import bellek_istemcisi

# (stored velocity, the trend a reader may repeat)
STORED = [
    pytest.param({"avg_velocity": 30, "sprints_analyzed": 3, "velocity_trend": "flat"}, None, id="stored before the fix"),
    pytest.param({"avg_velocity": 30, "sprints_analyzed": 3, "velocity_trend": None}, None, id="three sprints"),
    pytest.param({"avg_velocity": 30, "sprints_analyzed": 6, "velocity_trend": "flat"}, "flat", id="six flat sprints"),
]


@pytest_asyncio.fixture
async def db():
    async with bellek_istemcisi() as client, client._maker() as session:
        yield session


@pytest.mark.parametrize(("velocity", "trend"), STORED)
def test_the_chat_context(velocity: dict[str, Any], trend: str | None):
    text = _build_executive_context(None, {"velocity": velocity})
    assert f"| Trend: {trend or 'N/A'} |" in text


@pytest.mark.parametrize(("velocity", "trend"), STORED)
def test_the_semantic_metric(velocity: dict[str, Any], trend: str | None):
    points = {p.metric_id: p.value for p in project_from_cto({"velocity": velocity})}
    assert points.get("tech.velocity_trend") == trend


@pytest.mark.parametrize(("velocity", "trend"), STORED)
async def test_the_state_handed_to_other_agents(db, velocity: dict[str, Any], trend: str | None):
    await save_company_context(CompanyContext(org_id="org-1", last_cto_result={"velocity": velocity}), db)
    state = await enrich_state("ceo", {}, "org-1", db)
    assert state["__cto_summary"]["velocity_trend"] == trend


async def test_a_snapshot_projected_from_an_old_result_does_not_bring_the_trend_back(db, monkeypatch):
    snapshot = SimpleNamespace(values=lambda: {"tech.velocity_trend": "flat"}, period=SimpleNamespace(key="2026-12"),
                               currency="TRY", locale="tr", brief=None)
    monkeypatch.setattr("app.services.semantic.store.get_semantic_snapshot", AsyncMock(return_value=snapshot))
    old = {"velocity": {"sprints_analyzed": 3, "velocity_trend": "flat"}}
    await save_company_context(CompanyContext(org_id="org-1", last_cto_result=old), db)
    state = await enrich_state("ceo", {}, "org-1", db)
    assert state["__semantic_metrics"] == {"tech.velocity_trend": "flat"}
    assert state["__cto_summary"]["velocity_trend"] is None


# ── GitHub signals: a trend of commits needs commits ─────────────────────────

async def signals(db, signal_type: str, days_ago: list[int]) -> dict[str, Any]:
    now = datetime.now(UTC)
    db.add_all(CanonicalEngSignal(org_id="org-1", source="github", source_record_id=f"{signal_type}:{i}",
                                  signal_type=signal_type, occurred_at=now - timedelta(days=d), magnitude=1)
               for i, d in enumerate(days_ago))
    await db.commit()
    summary = await summarize_eng_signals("org-1", db)
    assert summary is not None
    return summary


async def test_no_commit_is_not_a_stable_trend(db):
    summary = await signals(db, "issue", [2])
    assert summary["velocity_trend"] is None


async def test_commits_only_in_the_recent_half_are_improving(db):
    assert (await signals(db, "commit", [2]))["velocity_trend"] == "improving"


async def test_the_same_number_of_commits_is_a_stable_trend(db):
    assert (await signals(db, "commit", [2, 20]))["velocity_trend"] == "stable"
