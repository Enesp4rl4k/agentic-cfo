"""Radar ve Bu hafta aynı yanıtı, aynı kaydı kullanır; yeni haftada yanıt dürüstçe geri sorulur.

Nakit radarındaki Yaptım / Ertele / Gerek yok düğmeleri `/bu-hafta` ile aynı uca (`POST /briefing/monday/respond`) yazar:
aynı eylem kimliği, aynı kayıt. Yineleme kayıt eklemez, değiştirme aynı kaydı günceller (zincirde), ve hangi ekrandan
verilirse verilsin diğer ekranda (GET briefing) görünür. Gelecek hafta: "Ertele" / "Yaptım" geri sorulur, önceki yanıt
tarihçe olarak görünür; "Gerek yok" geçerli kalır, sahip değiştirebilir.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest_asyncio
from sqlalchemy import select

from app.core import clock
from app.models.decision import Decision
from app.models.decision_log import DecisionLog
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload
from tests.test_receivable_chase import _item

P = "/api/v1"
NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
WEEK = "2025-02-01"
NEXT_WEEK = "2025-02-03"


@pytest_asyncio.fixture
async def client():
    with clock.pinned(NOW):
        async with bellek_istemcisi() as c:
            yield c


async def _company(client, tag: str):
    headers, org_id, _ = await kullanici(client, f"{tag}@radar.example.com")
    await upload(client, org_id, {"amount_cents": 80_000_00, "transaction_date": "2025-01-31", "type": "income"},
                 meta=statement("2025-01-31", 80_000_00))
    await _item(client, org_id, n=1, counterparty="Gama Market", amount_cents=50_000_00,
                issue_date=date(2025, 1, 10), due_date=date(2025, 2, 3))
    return headers, org_id


async def _get(client, headers, anchor: str = WEEK) -> dict:
    return (await client.get(f"{P}/briefing/monday?anchor_date={anchor}", headers=headers)).json()["data"]


async def _respond(client, headers, briefing: dict, response: str, anchor: str = WEEK):
    return await client.post(f"{P}/briefing/monday/respond", headers=headers, json={
        "response": response, "anchor_date": anchor, "fingerprint": briefing["fingerprint"]})


async def _logs(client, org_id: str) -> list[DecisionLog]:
    async with client._maker() as db:
        return list((await db.execute(select(DecisionLog).where(DecisionLog.org_id == org_id))).scalars())


async def _statements(client, org_id: str) -> list[Decision]:
    async with client._maker() as db:
        return list((await db.execute(select(Decision).where(
            Decision.org_id == org_id, Decision.target_type == "briefing").order_by(Decision.decided_at))).scalars())


async def test_the_radar_answering_twice_is_one_record_and_bu_hafta_shows_it(client):
    headers, org_id = await _company(client, "iki-kez")
    seen = await _get(client, headers)               # the radar and Bu hafta read the same briefing
    first = await _respond(client, headers, seen, "deferred")
    again = await _respond(client, headers, seen, "deferred")   # a second click, a stale tab
    assert first.status_code == again.status_code == 200
    assert first.json()["data"]["decision_id"] == again.json()["data"]["decision_id"]
    assert len(await _logs(client, org_id)) == 1
    assert len(await _statements(client, org_id)) == 1
    shown = await _get(client, headers)              # what Bu hafta (and the radar after a reload) shows
    assert shown["answer"]["response"] == "deferred"
    assert shown["answer"]["carried"] is False
    assert shown["answer"]["decision_id"] == first.json()["data"]["decision_id"]


async def test_changing_the_answer_updates_the_one_decision_and_chains_the_statement(client):
    headers, org_id = await _company(client, "degistir")
    seen = await _get(client, headers)
    first = await _respond(client, headers, seen, "deferred")
    changed = await _respond(client, headers, seen, "dismissed")
    assert changed.json()["data"]["decision_id"] == first.json()["data"]["decision_id"]
    logs = await _logs(client, org_id)
    assert len(logs) == 1 and logs[0].actual["owner_response"] == "dismissed"
    statements = await _statements(client, org_id)
    assert [(s.outcome, s.supersedes_id is None) for s in statements] == [("deferred", True), ("dismissed", False)]
    assert statements[1].supersedes_id == statements[0].id
    assert (await _get(client, headers))["answer"]["response"] == "dismissed"


async def test_next_week_a_deferred_action_comes_back_with_last_weeks_answer_as_history(client):
    headers, org_id = await _company(client, "gelecek-hafta")
    this = await _get(client, headers)
    await _respond(client, headers, this, "deferred")
    nxt = await _get(client, headers, NEXT_WEEK)
    assert nxt["briefing_id"] != this["briefing_id"]
    assert nxt["action_title"] == this["action_title"], "same action still proposed"
    assert nxt["answer"] is None                      # an "Ertele" must come back: it is asked again
    prev = nxt["previous_answer"]
    assert prev["response"] == "deferred" and prev["same_action"] is True and prev["answered_at"]
    # answering it this week is its own record; last week's stays
    await _respond(client, headers, nxt, "done", NEXT_WEEK)
    assert len(await _logs(client, org_id)) == 2
    assert (await _get(client, headers, NEXT_WEEK))["answer"]["response"] == "done"
    assert (await _get(client, headers, WEEK))["answer"]["response"] == "deferred"


async def test_next_week_a_dismissed_action_is_shown_with_the_earlier_answer_not_asked_blindly(client):
    headers, org_id = await _company(client, "gerek-yok")
    this = await _get(client, headers)
    await _respond(client, headers, this, "dismissed")
    nxt = await _get(client, headers, NEXT_WEEK)
    assert nxt["answer"]["response"] == "dismissed" and nxt["answer"]["carried"] is True
    assert nxt["previous_answer"] is None            # it is not also history: it stands
    assert len(await _logs(client, org_id)) == 1     # showing it wrote nothing
    changed = await _respond(client, headers, nxt, "done", NEXT_WEEK)
    assert changed.status_code == 200
    assert (await _get(client, headers, NEXT_WEEK))["answer"]["carried"] is False
    assert (await _get(client, headers, NEXT_WEEK))["answer"]["response"] == "done"


async def test_another_company_never_sees_this_companys_answer(client):
    headers, _ = await _company(client, "birinci")
    other, _ = await _company(client, "ikinci")
    await _respond(client, headers, await _get(client, headers), "dismissed")
    nxt = await _get(client, other, NEXT_WEEK)
    assert nxt["answer"] is None and nxt["previous_answer"] is None
