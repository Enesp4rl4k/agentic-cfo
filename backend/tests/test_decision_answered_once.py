"""A decision once recorded is not asked again and not recorded twice.

"Yaptım" on the weekly briefing, the "Aradım" mark with its promised day and the "hazırlandı" mark of a reminder draft
each used to leave one more record on every click (the history showed the same action twice, and a reload asked the
question again). Now the same answer again returns what is recorded; a different answer replaces it as a chain; and the
briefing says what was answered so the screen does not ask.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest_asyncio
from sqlalchemy import select

from app.core import clock
from app.models.decision import Decision
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload
from tests.test_receivable_chase import _item

P = "/api/v1"
NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
ANCHOR = "2025-02-01"


@pytest_asyncio.fixture
async def client():
    with clock.pinned(NOW):
        async with bellek_istemcisi() as c:
            yield c


async def _statements(client, org_id: str, target_type: str) -> list[Decision]:
    async with client._maker() as db:
        rows = await db.execute(
            select(Decision).where(Decision.org_id == org_id, Decision.target_type == target_type).order_by(Decision.decided_at)
        )
        return list(rows.scalars().all())


async def _briefing_company(client, tag: str):
    headers, org_id, _ = await kullanici(client, f"{tag}@yanit.com")
    await upload(
        client, org_id,
        {"amount_cents": 80_000_00, "transaction_date": "2025-01-31", "type": "income"},
        meta=statement("2025-01-31", 80_000_00),
    )
    return headers, org_id


async def _respond(client, headers, fingerprint: str, response: str):
    return await client.post(
        f"{P}/briefing/monday/respond", headers=headers,
        json={"response": response, "anchor_date": ANCHOR, "fingerprint": fingerprint},
    )


async def test_yaptim_twice_is_one_record_and_the_briefing_remembers_the_answer(client):
    headers, org_id = await _briefing_company(client, "yaptim-iki")
    first = (await client.get(f"{P}/briefing/monday?anchor_date={ANCHOR}", headers=headers)).json()["data"]
    assert first["answer"] is None

    a = await _respond(client, headers, first["fingerprint"], "done")
    b = await _respond(client, headers, first["fingerprint"], "done")
    assert a.status_code == b.status_code == 200
    assert a.json()["data"]["decision_id"] == b.json()["data"]["decision_id"]
    assert len(await _statements(client, org_id, "briefing")) == 1

    # A reload (a new GET) says what is recorded; the question is not asked again.
    again = (await client.get(f"{P}/briefing/monday?anchor_date={ANCHOR}", headers=headers)).json()["data"]
    assert again["answer"]["response"] == "done"
    assert again["answer"]["decision_id"] == a.json()["data"]["decision_id"]
    # ...and a tab that still holds the old fingerprint repeating the same answer gets the record, not a 409.
    stale = await _respond(client, headers, "eski-parmak-izi", "done")
    assert stale.status_code == 200
    assert len(await _statements(client, org_id, "briefing")) == 1


async def test_a_different_answer_replaces_the_first_as_a_chain(client):
    headers, org_id = await _briefing_company(client, "yaptim-degis")
    fingerprint = (await client.get(f"{P}/briefing/monday?anchor_date={ANCHOR}", headers=headers)).json()["data"]["fingerprint"]
    await _respond(client, headers, fingerprint, "done")
    await _respond(client, headers, fingerprint, "deferred")
    first, second = await _statements(client, org_id, "briefing")
    assert second.supersedes_id == first.id
    assert second.outcome == "deferred"
    answer = (await client.get(f"{P}/briefing/monday?anchor_date={ANCHOR}", headers=headers)).json()["data"]["answer"]
    assert answer["response"] == "deferred"


async def test_the_same_chase_mark_again_adds_no_record_a_changed_day_does(client):
    owner, org_id, _ = await kullanici(client, "ara-iki@yanit.com")
    item = await _item(client, org_id)
    url = f"{P}/ledger/open-items/{item}/chase"
    body = {"note": "Salı aradım", "promised_on": "2026-12-20"}
    ids = {(await client.put(url, headers=owner, json=body)).json()["data"].get("id") for _ in range(2)}
    assert len(await _statements(client, org_id, "open_item")) == 1, ids
    await client.put(url, headers=owner, json={**body, "promised_on": "2026-12-22"})
    assert len(await _statements(client, org_id, "open_item")) == 2


async def test_preparing_the_same_draft_twice_the_same_day_is_one_record(client):
    owner, org_id, _ = await kullanici(client, "hazir-iki@yanit.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", due_date=date(2026, 11, 12))
    url = f"{P}/ledger/open-items/{item}/reminder-draft/prepared"
    for _ in range(2):
        assert (await client.post(url, headers=owner, json={"tone": "nazik", "action": "copied"})).status_code == 200
    assert len(await _statements(client, org_id, "customer_reminder")) == 1
    # Another way of preparing it (opening the mail app) is another thing the owner did.
    await client.post(url, headers=owner, json={"tone": "nazik", "action": "mail_opened"})
    assert len(await _statements(client, org_id, "customer_reminder")) == 2
