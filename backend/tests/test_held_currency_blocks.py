# ruff: noqa: F811
"""Bulk currency choice for a text PDF held as "birden çok hesap": one choice per account block (or per file), never a guess.

The rows come from the real ingest (`_upload`) and are then shaped like the rows `ingest.metin_cok_hesap.bekle` holds: no currency,
`currency_unreadable` = "birden çok hesap", `sheet_conflict`, a block number (`hesap_blogu`) and a balance chain per block.
"""
from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision import Decision
from app.models.held_transaction import HeldTransaction
from app.models.transaction import Transaction
from app.services.ingest.metin_cok_hesap import KOD
from tests.api_helpers import kullanici
from tests.test_ingest_no_silent_defaults import (  # noqa: F401  (a fixture, reused below)
    _llm,
    _upload,
    ortam,
)

pytestmark = pytest.mark.real_currency

LIST = "/api/v1/held-rows/currency-groups"
ANSWER = f"{LIST}/answer"
UNDO = f"{LIST}/undo"

# block 1 (a lira account), block 2 (a dollar account): each its own running balance, in file order
CHAIN = [
    (1, "income", 100_000, 1_100_000), (1, "expense", 20_000, 1_080_000), (1, "expense", 30_000, 1_050_000), (1, "income", 5_000, 1_055_000),
    (2, "income", 9_000, 309_000), (2, "expense", 1_000, 308_000), (2, "expense", 2_000, 306_000), (2, "income", 500, 306_500),
]


@pytest_asyncio.fixture
async def env(ortam):
    yield ortam


async def held_file(env, monkeypatch, email: str, *, whole_file: bool = False, break_chain_in: int | None = None):
    """A file of eight held rows: two blocks of four (or one block-less file), the chain of each exact unless broken."""
    client, tmp_path = env
    headers, org_id, user_id = await kullanici(client, email)
    rows = [_llm(date=f"{1 + i:02d}.03.2026", amount=1500 + i, description=f"satir-{i}") for i in range(len(CHAIN))]
    job_id, _ = await _upload(client, tmp_path, monkeypatch, rows, org_id)
    async with client._maker() as db:
        held = {h.payload["description"]: h for h in (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars()}
        for i, (block, kind, amount, balance) in enumerate(CHAIN):
            h = held[f"satir-{i}"]
            payload: dict[str, Any] = dict(h.payload)
            payload.update(
                currency=None, currency_unreadable=KOD, sheet_conflict=True, hold_reasons=["currency_unreadable", "sheet_conflict"],
                type=kind, amount_cents=amount, balance_cents=balance + (7 if block == break_chain_in and i % 4 == 2 else 0),
                transaction_date=f"2026-03-{1 + i:02d}", file_pos=i,
            )
            payload.pop("hesap_blogu", None)
            if not whole_file:
                payload["hesap_blogu"] = {"no": block, "ad": None}
            h.payload = payload
        await db.commit()
    return client, headers, org_id, user_id, job_id


async def snapshot(client, job_id: str) -> dict[str, tuple[str, dict[str, Any]]]:
    async with client._maker() as db:
        found = (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id).execution_options(populate_existing=True))).scalars().all()
        return {h.id: (h.status, dict(h.payload)) for h in found}


async def transactions(client, job_id: str) -> list[Transaction]:
    async with client._maker() as db:
        return list((await db.execute(select(Transaction).where(Transaction.job_id == job_id))).scalars().all())


async def test_the_file_is_offered_one_choice_per_block_and_listing_changes_nothing(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b1@x.com")
    before = await snapshot(client, job_id)
    asked = (await client.get(LIST, headers=headers)).json()["data"]["files"]
    assert len(asked) == 1 and asked[0]["job_id"] == job_id and asked[0]["whole_file"] is False
    assert [(g["no"], g["rows"], g["chain"]["state"]) for g in asked[0]["groups"]] == [(1, 4, "ok"), (2, 4, "ok")]
    assert asked[0]["groups"][0]["first_date"] == "2026-03-01" and asked[0]["groups"][1]["last_date"] == "2026-03-08"
    # an unanswered proposal changes no figure: no row moved, nothing booked, no decision written
    assert await snapshot(client, job_id) == before
    assert await transactions(client, job_id) == []
    async with client._maker() as db:
        assert (await db.execute(select(Decision).where(Decision.kind == "held_row_resolution"))).scalars().all() == []


async def test_a_choice_applies_to_exactly_that_block_and_two_blocks_keep_their_own_currencies(env, monkeypatch):
    client, headers, _, user_id, job_id = await held_file(env, monkeypatch, "b2@x.com")
    first = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 1, "currency": "try"})
    assert first.status_code == 200, first.text
    data = first.json()["data"]
    assert data["resolved"] == 4 and data["still_waiting_in_file"] == 4 and len(data["decision_ids"]) == 4 and data["currency"] == "TRY"
    # exactly block 1 moved; block 2 still waits, untouched, and the run is not complete
    state = await snapshot(client, job_id)
    assert sorted(p["hesap_blogu"]["no"] for s, p in state.values() if s == "released") == [1, 1, 1, 1]
    assert all(p["currency"] is None and p["sheet_conflict"] for s, p in state.values() if s == "pending")
    async with client._maker() as db:
        assert (await db.get(AnalysisJob, job_id)).status == JobStatus.AWAITING_REVIEW
    assert {t.currency for t in await transactions(client, job_id)} == {"TRY"}

    second = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 2, "currency": "USD"})
    assert second.status_code == 200 and second.json()["data"]["resolved"] == 4
    txs = await transactions(client, job_id)
    assert sorted({t.currency for t in txs}) == ["TRY", "USD"] and len([t for t in txs if t.currency == "USD"]) == 4
    # every row is a recorded decision of the person who chose, with the block named in the note
    async with client._maker() as db:
        decisions = [d for d in (await db.execute(select(Decision))).scalars() if d.kind == "held_row_resolution"]
    assert len(decisions) == 8 and {d.decided_by for d in decisions} == {user_id} and {d.decided_via for d in decisions} == {"human"}
    assert {d.reason for d in decisions} == {"toplu para birimi: TRY (1. bölüm)", "toplu para birimi: USD (2. bölüm)"}
    assert (await client.get(LIST, headers=headers)).json()["data"]["files"] == []


async def test_a_chain_that_does_not_hold_keeps_the_block_held_with_a_plain_reason_and_writes_nothing(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b3@x.com", break_chain_in=2)
    asked = (await client.get(LIST, headers=headers)).json()["data"]["files"][0]["groups"]
    assert [g["chain"]["state"] for g in asked] == ["ok", "broken"] and "birbirini tutmuyor" in asked[1]["chain"]["reason"]
    before = await snapshot(client, job_id)
    refused = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 2, "currency": "USD"})
    assert refused.status_code == 422 and "birbirini tutmuyor" in refused.json()["error"]
    assert await snapshot(client, job_id) == before and await transactions(client, job_id) == []
    # the other block is its own account: its chain holds, so it can be answered
    ok = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 1, "currency": "TRY"})
    assert ok.status_code == 200 and ok.json()["data"]["resolved"] == 4


async def test_a_row_with_another_open_question_keeps_the_block_held(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b4@x.com")
    async with client._maker() as db:
        row = (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars().first()
        block = row.payload["hesap_blogu"]["no"]
        row.payload = {**row.payload, "date_ambiguous": True, "hold_reasons": ["currency_unreadable", "sheet_conflict", "date_ambiguous"]}
        await db.commit()
    before = await snapshot(client, job_id)
    refused = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": block, "currency": "TRY"})
    assert refused.status_code == 422 and "başka bir sorusu" in refused.json()["error"]
    assert await snapshot(client, job_id) == before


async def test_a_file_whose_blocks_cannot_be_told_apart_is_one_whole_file_choice(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b5@x.com", whole_file=True, break_chain_in=None)
    # without blocks the eight rows are one chain: the second account's opening does not follow the first account's last balance
    asked = (await client.get(LIST, headers=headers)).json()["data"]["files"][0]
    assert asked["whole_file"] is True and [(g["no"], g["rows"]) for g in asked["groups"]] == [(0, 8)]
    assert asked["groups"][0]["chain"]["state"] == "broken"          # two accounts read as one account do not chain: stays held
    refused = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 0, "currency": "TRY"})
    assert refused.status_code == 422 and await transactions(client, job_id) == []


async def test_a_whole_file_choice_applies_to_every_row_when_its_chain_holds(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b6@x.com", whole_file=True)
    async with client._maker() as db:      # one account only: block 2's balances continue block 1's
        for h in (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars():
            i = h.payload["file_pos"]
            if i >= 4:
                balance = [1_055_000 + 9_000, 1_055_000 + 8_000, 1_055_000 + 6_000, 1_055_000 + 6_500][i - 4]
                h.payload = {**h.payload, "balance_cents": balance}
        await db.commit()
    asked = (await client.get(LIST, headers=headers)).json()["data"]["files"][0]
    assert asked["whole_file"] is True and asked["groups"][0]["chain"]["state"] == "ok"
    done = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 0, "currency": "EUR"})
    assert done.status_code == 200 and done.json()["data"]["resolved"] == 8
    assert {t.currency for t in await transactions(client, job_id)} == {"EUR"}


async def test_the_answer_is_taken_back_like_a_single_rows_and_every_row_is_asked_again(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b7@x.com")
    before = await snapshot(client, job_id)
    done = (await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 1, "currency": "TRY"})).json()["data"]
    assert len(await transactions(client, job_id)) == 4
    undone = await client.post(UNDO, headers=headers, json={"decision_ids": done["decision_ids"]})
    assert undone.status_code == 200 and undone.json()["data"]["undone"] == 4, undone.text
    assert await transactions(client, job_id) == []
    after = await snapshot(client, job_id)
    assert {k: (s, {kk: v for kk, v in p.items() if not kk.startswith("_")}) for k, (s, p) in after.items()} == \
           {k: (s, {kk: v for kk, v in p.items() if not kk.startswith("_")}) for k, (s, p) in before.items()}
    assert [g["no"] for g in (await client.get(LIST, headers=headers)).json()["data"]["files"][0]["groups"]] == [1, 2]
    # the decision history keeps both: the answer and its withdrawal
    async with client._maker() as db:
        outcomes = sorted(d.outcome for d in (await db.execute(select(Decision))).scalars() if d.kind == "held_row_resolution")
    assert outcomes.count("withdrawn") == 4


async def test_an_answer_that_cannot_be_taken_back_exactly_is_refused_and_nothing_changes(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b8@x.com")
    first = (await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 1, "currency": "TRY"})).json()["data"]
    await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 2, "currency": "USD"})   # the last rows: the run completes
    mid = await snapshot(client, job_id)
    refused = await client.post(UNDO, headers=headers, json={"decision_ids": first["decision_ids"]})
    assert refused.status_code == 422 and "tamamlanmasını" in refused.json()["error"]
    assert await snapshot(client, job_id) == mid and len(await transactions(client, job_id)) == 8


async def test_another_company_cannot_answer_or_undo_and_a_bad_currency_or_block_is_refused(env, monkeypatch):
    client, headers, _, _, job_id = await held_file(env, monkeypatch, "b9@x.com")
    other, _, _ = await kullanici(client, "b9-other@x.com")
    assert (await client.post(ANSWER, headers=other, json={"job_id": job_id, "group_no": 1, "currency": "TRY"})).status_code == 404
    assert (await client.get(LIST, headers=other)).json()["data"]["files"] == []
    assert (await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 1, "currency": "T1Y"})).status_code == 422
    assert (await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 9, "currency": "TRY"})).status_code == 404
    done = (await client.post(ANSWER, headers=headers, json={"job_id": job_id, "group_no": 1, "currency": "TRY"})).json()["data"]
    assert (await client.post(UNDO, headers=other, json={"decision_ids": done["decision_ids"]})).status_code == 422
    assert len(await transactions(client, job_id)) == 4
