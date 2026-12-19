"""Prova 10 bulgu 3: bir yanıt = karar geçmişinde tek kayıt = tek geri alma; rakamlar yarım kalmaz."""
from __future__ import annotations

from typing import Any

import pytest_asyncio
from sqlalchemy import select

from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import Decision, DecisionKind
from app.models.open_item import OpenItem
from app.services.ledger import ledger_summary
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_duplicate_resolution_radar import FULL, SHORT, _radar_out, _upload

UNDO = "/api/v1/held-rows/answers/undo"
GROUP = "/api/v1/ledger/rows/resolve-group"
NUMBERS = ("A-1", "A-2", "A-3")


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _setup(client, email: str):
    headers, org_id, _ = await kullanici(client, email)
    for n in NUMBERS:
        await _upload(client, org_id, number=n, who=FULL)
    for n in NUMBERS:
        await _upload(client, org_id, number=n, who=SHORT)
    return headers, org_id, await _held_ids(client, org_id)


async def _held_ids(client, org_id) -> list[str]:
    async with client._maker() as db:
        return sorted(str(i) for i in (await db.execute(select(CanonicalTransaction.id).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.ledger_status == "possible_duplicate"))).scalars())


async def _figures(client, org_id) -> dict[str, Any]:
    async with client._maker() as db:
        rows = sorted((r.source_record_id, r.amount_cents, r.ledger_status) for r in (await db.execute(select(CanonicalTransaction))).scalars())
        items = sorted((i.document_id, i.amount_cents, i.status) for i in (await db.execute(select(OpenItem))).scalars())
        return {"radar_out": await _radar_out(client, org_id), "rows": rows, "items": items, "summary": await ledger_summary(db, org_id)}


async def _decisions(client) -> list[Decision]:
    async with client._maker() as db:
        return list((await db.execute(select(Decision).where(Decision.kind == DecisionKind.DUPLICATE_RESOLUTION.value))).scalars())


async def test_one_answer_for_many_rows_is_one_decision_and_one_undo_restores_every_figure(client):
    headers, org_id, held = await _setup(client, "p10g1@example.com")
    assert len(held) == 3
    before = await _figures(client, org_id)
    res = await client.post(GROUP, headers=headers, json={"action": "keep", "row_ids": held})
    assert res.status_code == 200, res.text
    assert (await _figures(client, org_id))["radar_out"] > before["radar_out"]   # "Başka hesap": the rows count
    standing = await _decisions(client)
    assert len(standing) == 1                                                    # ONE entry for the ONE answer
    assert standing[0].after["rows"] == 3
    undo = await client.post(UNDO, headers=headers, json={"decision_id": standing[0].id})
    assert undo.status_code == 200, undo.text
    assert await _figures(client, org_id) == before                              # all rows, the exact previous figures
    assert sorted(d.outcome for d in await _decisions(client)) == ["kept_separate", "withdrawn"]  # one answer, one withdrawal
    assert await _held_ids(client, org_id) == held


async def test_excluding_many_rows_goes_back_in_one_step_too(client):
    headers, org_id, held = await _setup(client, "p10g2@example.com")
    before = await _figures(client, org_id)
    assert (await client.post(GROUP, headers=headers, json={"action": "exclude", "row_ids": held})).status_code == 200
    only = (await _decisions(client))[0]
    assert (await client.post(UNDO, headers=headers, json={"decision_id": only.id})).status_code == 200
    assert await _figures(client, org_id) == before


async def test_an_undo_that_cannot_restore_every_row_changes_nothing(client):
    from datetime import date

    from app.models.open_item_match import OpenItemMatch

    headers, org_id, held = await _setup(client, "p10g3@example.com")
    assert (await client.post(GROUP, headers=headers, json={"action": "keep", "row_ids": held})).status_code == 200
    async with client._maker() as db:
        row = await db.get(CanonicalTransaction, held[-1])
        item = (await db.execute(select(OpenItem).where(OpenItem.source_job_id == row.source_job_id).order_by(OpenItem.document_id))).scalars().all()[-1]
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item.id, ledger_row_id=held[-1], amount_cents=1_000, method="test",
                             status="confirmed", matched_on=date(2026, 11, 20)))
        await db.commit()
    before = await _figures(client, org_id)
    res = await client.post(UNDO, headers=headers, json={"decision_id": (await _decisions(client))[0].id})
    assert res.status_code == 422
    assert await _figures(client, org_id) == before     # no half state: the first rows were not put back either
    assert [d.outcome for d in await _decisions(client)] == ["kept_separate"]


async def test_the_group_answer_refuses_a_row_that_is_not_waiting_and_writes_nothing(client):
    headers, org_id, held = await _setup(client, "p10g4@example.com")
    before = await _figures(client, org_id)
    other = (await _figures(client, org_id))["rows"][0]
    async with client._maker() as db:
        active = (await db.execute(select(CanonicalTransaction.id).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.ledger_status == "active").limit(1))).scalar_one()
    res = await client.post(GROUP, headers=headers, json={"action": "keep", "row_ids": [*held, str(active)]})
    assert res.status_code == 409 and other
    assert await _figures(client, org_id) == before
    assert await _decisions(client) == []


def test_the_history_says_how_many_rows_one_answer_covered():
    from app.services.decision_history_question import question_answer

    q, a = question_answer("duplicate_resolution", "kept_separate", {"rows": 5})
    assert "satırlar" in q and a == "Hayır, ayrı kayıtlar: 5 satır toplamlarda sayıldı"
    assert question_answer("duplicate_resolution", "kept_separate", {"ledger_status": "active"})[1].startswith("Hayır, ayrı bir kayıt")
