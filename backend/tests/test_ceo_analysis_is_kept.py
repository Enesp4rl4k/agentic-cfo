"""The analysis a user ran is still there after the page is reloaded: the page reads the company record."""
from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.agent_job import AgentJob
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.user import User
from app.services.company_context import get_company_context
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_ceo_money_units import CSV, TRANSACTIONS


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _analyze(client, tmp_path, route: str, headers, org_id, user_id):
    if route == "analyze":
        return await client.post("/api/v1/ceo/analyze", json={"transactions": TRANSACTIONS}, headers=headers)
    path = tmp_path / "ekstre.csv"
    path.write_text(CSV, encoding="utf-8")
    async with client._maker() as db:
        db.add(AnalysisJob(id="job-1", org_id=org_id, user_id=user_id, file_path=str(path), file_type="csv",
                           filename="ekstre.csv", status=JobStatus.COMPLETED))
        await db.commit()
    return await client.post("/api/v1/ceo/analyze-from-job/job-1", json={}, headers=headers)


async def _stored(client, org_id):
    async with client._maker() as db:
        return (await get_company_context(org_id, db)).last_ceo_result


@pytest.mark.parametrize("route", ["analyze", "analyze-from-job"])
async def test_the_result_is_kept(client, tmp_path, route):
    """Without a language model the categories are below the review threshold, so the run waits for the owner first."""
    headers, org_id, user_id = await kullanici(client, "a@a.com")
    r = await _analyze(client, tmp_path, route, headers, org_id, user_id)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    async with client._maker() as db:
        waiting = (await db.execute(select(AgentJob).where(AgentJob.org_id == org_id))).scalars().all()
    assert [w.agent_type for w in waiting] == ["ceo"]   # nothing of the run was left anywhere
    assert (data["stored"], data["not_stored_reason"], data["awaiting_review"]) == (False, "held_for_review", True)
    assert await _stored(client, org_id) is None

    r = await client.post(f"/api/v1/agent-jobs/{waiting[0].id}/approve", headers=headers, json={})
    assert r.status_code == 200, r.text
    stored = await _stored(client, org_id)
    for key in ("financial_summary", "board_deck", "strategic_priorities", "cross_risks"):
        assert stored[key] == data[key], key


async def _keep(client, email: str, state: dict[str, Any]) -> dict[str, Any]:
    from app.api.ceo_store import keep_ceo_result

    async with client._maker() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one()
        return await keep_ceo_result(db, user, state, "job-1")


CONFIDENT = {"board_deck": {"slides": [{"title": "Özet"}]}, "min_confidence": 0.9,
             "logs": [{"step": "ceo", "ok": True, "confidence": 0.9}]}


async def test_a_confident_result_is_the_companys_at_once(client):
    _, org_id, _ = await kullanici(client, "a@a.com")
    assert await _keep(client, "a@a.com", CONFIDENT) == {"stored": True, "not_stored_reason": None}
    assert (await _stored(client, org_id))["board_deck"] == CONFIDENT["board_deck"]


async def test_a_read_only_member_does_not_replace_the_companys(client):
    _, org_id, _ = await kullanici(client, "a@a.com", role="viewer")
    assert await _keep(client, "a@a.com", CONFIDENT) == {"stored": False, "not_stored_reason": "read_only"}
    assert await _stored(client, org_id) is None


@pytest.mark.parametrize("route", ["analyze", "analyze-from-job"])
async def test_without_a_company_there_is_nowhere_to_keep_it(client, tmp_path, route):
    headers, org_id, user_id = await kullanici(client, "a@a.com", attach_org=False)
    r = await _analyze(client, tmp_path, route, headers, org_id, user_id)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["stored"] is False
