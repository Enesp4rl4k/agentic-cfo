"""Prova 9, bulgu 4: yanlış satır/yön yanıtı geri alınır; her rakam kuruşu kuruşuna önceki değerine döner.

Satır yanıtı (bekleyen satır serbest bırakıldı / düzeltildi / reddedildi) ve "bu satır başka yüklemenin aynısı mı?" yanıtı
geri alınabilir. Hesap yanıtlarının geri alınması #293'te vardı (`test_prova8_duzeltmeleri`). Rakamlar elle yazıldı:
100.000,00 açılış, dört çıkış 10.000,00 (bakiyeler 90.000 .. 60.000).
"""
from __future__ import annotations

from datetime import date
from typing import Any

import pytest_asyncio
from sqlalchemy import func, select

from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import Decision, DecisionKind
from app.models.held_transaction import HeldTransaction
from app.models.open_item import OpenItem
from app.models.transaction import Transaction
from app.services import held_rows
from app.services.cash_radar import compute_cash_radar
from app.services.decision_history import row_of
from app.services.ledger import ledger_summary
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_balance_reverify import FOUR, _held_statement, _meta, _rows

ANCHOR = date(2026, 3, 14)
UNDO = "/api/v1/held-rows/answers/undo"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _figures(client, org_id: str, job_id: str) -> dict[str, Any]:
    """Everything a figure is read from: the radar, the ledger's totals, the stored rows and the statement's proof."""
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
        summary = await ledger_summary(db, org_id)
        count = lambda model: db.scalar(select(func.count()).select_from(model))  # noqa: E731
        statuses = dict((await db.execute(select(HeldTransaction.status, func.count()).group_by(HeldTransaction.status))).all())
        amounts = sorted((r.amount_cents, r.direction, r.ledger_status) for r in (await db.execute(select(CanonicalTransaction))).scalars())
        return {
            "start": (radar.starting_cash_cents, radar.starting_cash_as_of), "unproven": radar.unproven_statements,
            "weeks": [w.end_balance_cents for w in radar.weeks], "summary": summary, "held": statuses, "ledger": amounts,
            "transactions": await count(Transaction), "open_items": await count(OpenItem),
            "proof": {k: (await _meta(client, job_id)).get("balance_proof", {}).get(k) for k in ("state", "basis", "reason")},
        }


async def _answer(client, org_id: str, user_id: str, ids: list[str], *, release: bool = True, fix: str | None = "expense"):
    async with client._maker() as db:
        return await held_rows.resolve(
            db, org_id, user_id=user_id, release=release, ids=ids, corrections={i: {"type": fix} for i in ids} if fix else None,
        )


async def _decision_for(client, row_id: str) -> str:
    async with client._maker() as db:
        return (await db.execute(
            select(Decision.id).where(Decision.kind == DecisionKind.HELD_ROW_RESOLUTION.value, Decision.target_id == row_id)
            .order_by(Decision.decided_at.desc()).limit(1)
        )).scalar_one()


async def test_a_row_answered_with_the_wrong_direction_is_taken_back_to_the_kurus(client):
    headers, org_id, user_id = await kullanici(client, "p9u1@example.com")
    job_id, ids = await _held_statement(client, org_id, _rows(*FOUR))
    await _answer(client, org_id, user_id, [ids[0], ids[1], ids[2]])
    before = await _figures(client, org_id, job_id)
    assert before["held"] == {"pending": 1, "released": 3}

    await _answer(client, org_id, user_id, [ids[3]], fix="income")   # the wrong direction: a payment counted as money in
    wrong = await _figures(client, org_id, job_id)
    assert wrong != before and wrong["held"] == {"released": 4}
    answer_id = await _decision_for(client, ids[3])

    res = await client.post(UNDO, headers=headers, json={"decision_id": answer_id})
    assert res.status_code == 200, res.text
    assert await _figures(client, org_id, job_id) == before     # every figure, exactly

    # The history keeps both: the answer and its withdrawal, and the answer names the direction that was chosen.
    async with client._maker() as db:
        first = await db.get(Decision, answer_id)
        line = row_of(first, __import__("types").SimpleNamespace(
            items={}, matches={}, plans={}, related={}, briefings={}, superseded={answer_id: "x"}))
    assert line["answer"] == "Evet, düzeltilerek: toplamlara girdi · Yön: Gelir"
    assert "Yön: Gelir" in line["after_lines"] and "Yön: belirsiz" in line["before_lines"]
    again = await client.post(UNDO, headers=headers, json={"decision_id": answer_id})
    assert again.status_code == 422                           # already taken back

    # The question is open again and can be answered the right way: the figures are the right ones.
    await _answer(client, org_id, user_id, [ids[3]])
    right = await _figures(client, org_id, job_id)
    assert right["summary"] != wrong["summary"] and right["start"] == (60_000_00, "2026-03-12")


async def test_a_rejected_row_is_taken_back_to_the_kurus(client):
    headers, org_id, user_id = await kullanici(client, "p9u2@example.com")
    job_id, ids = await _held_statement(client, org_id, _rows(*FOUR))
    await _answer(client, org_id, user_id, [ids[0], ids[1], ids[2]])
    before = await _figures(client, org_id, job_id)
    await _answer(client, org_id, user_id, [ids[3]], release=False, fix=None)
    assert (await _figures(client, org_id, job_id)) != before
    res = await client.post(UNDO, headers=headers, json={"decision_id": await _decision_for(client, ids[3])})
    assert res.status_code == 200, res.text
    assert await _figures(client, org_id, job_id) == before


async def test_another_companys_answer_cannot_be_taken_back(client):
    _, org_a, user_a = await kullanici(client, "p9u3@example.com")
    headers_b, _org_b, _ = await kullanici(client, "p9u4@example.com")
    job_id, ids = await _held_statement(client, org_a, _rows(*FOUR))
    await _answer(client, org_a, user_a, [ids[0]])
    res = await client.post(UNDO, headers=headers_b, json={"decision_id": await _decision_for(client, ids[0])})
    assert res.status_code == 422
    assert (await _figures(client, org_a, job_id))["held"] == {"pending": 3, "released": 1}


async def test_an_answer_that_completed_the_run_is_refused_not_half_undone(client):
    headers, org_id, user_id = await kullanici(client, "p9u5@example.com")
    job_id, ids = await _held_statement(client, org_id, _rows(*FOUR))
    await _answer(client, org_id, user_id, [ids[0]])
    async with client._maker() as db:
        db.add(Decision(
            org_id=org_id, kind=DecisionKind.HELD_RUN_RELEASE.value, target_type="analysis_job", target_id=job_id,
            outcome="approved", decided_via="human", decided_by=user_id, reason="rows_released", evidence_refs=[],
        ))
        await db.commit()
    before = await _figures(client, org_id, job_id)
    res = await client.post(UNDO, headers=headers, json={"decision_id": await _decision_for(client, ids[0])})
    assert res.status_code == 422 and "tamamlanmasını" in res.text, res.text
    assert await _figures(client, org_id, job_id) == before
