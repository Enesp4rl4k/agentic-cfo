"""Prova 9, bulgu 4: "bu satır başka yüklemenin aynısı mı?" yanıtı geri alınır; radar ve defter rakamları kuruşu kuruşuna döner."""
from __future__ import annotations

from datetime import date
from typing import Any

import pytest_asyncio
from sqlalchemy import select

from app.core.invoice_identity import open_item_key
from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import Decision, DecisionKind
from app.models.open_item import OpenItem
from app.services.ledger import ledger_summary
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_duplicate_resolution_radar import FULL, SHORT, _held, _radar_out, _resolve, _upload

UNDO = "/api/v1/held-rows/answers/undo"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _figures(client, org_id: str) -> dict[str, Any]:
    async with client._maker() as db:
        rows = sorted((r.source_record_id, r.amount_cents, r.ledger_status) for r in (await db.execute(select(CanonicalTransaction))).scalars())
        items = sorted((i.document_id, i.amount_cents, i.status) for i in (await db.execute(select(OpenItem))).scalars())
        return {"radar_out": await _radar_out(client, org_id), "rows": rows, "items": items, "summary": await ledger_summary(db, org_id)}


async def _answer_id(client, row_id: str) -> str:
    async with client._maker() as db:
        return (await db.execute(select(Decision.id).where(
            Decision.kind == DecisionKind.DUPLICATE_RESOLUTION.value, Decision.target_id == row_id,
        ).order_by(Decision.decided_at.desc()).limit(1))).scalar_one()


async def _two_spellings(client, email: str):
    headers, org_id, _ = await kullanici(client, email)
    await _upload(client, org_id, who=FULL)
    await _upload(client, org_id, who=SHORT)
    return headers, org_id, await _held(client, org_id)


async def test_keeping_a_row_separate_is_taken_back_to_the_kurus(client):
    headers, org_id, held = await _two_spellings(client, "p9d1@example.com")
    before = await _figures(client, org_id)
    assert before["radar_out"] == 100_000
    await _resolve(client, headers, held.id, "keep")
    assert (await _figures(client, org_id))["radar_out"] == 200_000   # separate money: counted twice
    res = await client.post(UNDO, headers=headers, json={"decision_id": await _answer_id(client, held.id)})
    assert res.status_code == 200, res.text
    assert await _figures(client, org_id) == before
    assert (await _held(client, org_id)).id == held.id                # the question waits again


async def test_excluding_a_row_is_taken_back_to_the_kurus_and_can_be_answered_again(client):
    headers, org_id, held = await _two_spellings(client, "p9d2@example.com")
    before = await _figures(client, org_id)
    await _resolve(client, headers, held.id, "exclude")
    res = await client.post(UNDO, headers=headers, json={"decision_id": await _answer_id(client, held.id)})
    assert res.status_code == 200, res.text
    assert await _figures(client, org_id) == before
    await _resolve(client, headers, held.id, "keep")                   # answerable again, the other way
    assert (await _figures(client, org_id))["radar_out"] == 200_000


async def test_the_withdrawal_is_in_the_history_and_a_second_undo_is_refused(client):
    headers, _org_id, held = await _two_spellings(client, "p9d3@example.com")
    await _resolve(client, headers, held.id, "keep")
    answer = await _answer_id(client, held.id)
    assert (await client.post(UNDO, headers=headers, json={"decision_id": answer})).status_code == 200
    assert (await client.post(UNDO, headers=headers, json={"decision_id": answer})).status_code == 422
    async with client._maker() as db:
        chain = (await db.execute(select(Decision).where(Decision.kind == DecisionKind.DUPLICATE_RESOLUTION.value))).scalars().all()
    assert sorted(d.outcome for d in chain) == ["kept_separate", "withdrawn"]


async def test_a_kept_row_with_confirmed_money_is_refused_and_left_as_it_is(client):
    from app.models.open_item_match import OpenItemMatch

    headers, org_id, held = await _two_spellings(client, "p9d4@example.com")
    await _resolve(client, headers, held.id, "keep")
    async with client._maker() as db:
        item = (await db.execute(select(OpenItem).where(OpenItem.document_id == open_item_key(held.source_record_id)))).scalar_one()
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item.id, ledger_row_id=held.id, amount_cents=1_000, method="test",
                             status="confirmed", matched_on=date(2026, 11, 20)))
        await db.commit()
    before = await _figures(client, org_id)
    res = await client.post(UNDO, headers=headers, json={"decision_id": await _answer_id(client, held.id)})
    assert res.status_code == 422 and "eşleşme" in res.text
    assert await _figures(client, org_id) == before
