"""Pilot rehearsal 7, finding 1: a statement that states no account and one that does, with the same lines.

Nothing tells whether they are one account uploaded twice or two accounts with equal lines. The later file's rows wait out of
every total (`possible_duplicate`) and the person answers ONE question for the file: the same account (not added) or another
account (added). The preview says so before anything is written. Both-IBAN cases are unchanged."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.canonical_transaction import CanonicalTransaction
from app.models.direction_mapping import (
    DirectionMapping,  # noqa: F401  (registers the table the preview reads)
)
from app.models.transaction import Transaction
from app.services.account_question import rows_to_wait
from app.services.ledger import append_job
from app.services.ledger_documents import ACTIVE, POSSIBLE_DUPLICATE
from tests.test_ledger_category_correction import _org

IBAN = "iban:TR990006200000000000700025"
DAY = datetime(2026, 12, 1, tzinfo=UTC)
ROWS = ((1_382_600, "income", "E4-1"), (345_650, "expense", "E4-2"), (2_073_900, "income", "E4-4"))


async def _upload(client, org, uid, identity, name):
    async with client._maker() as db:
        meta = {"balance_proof": {"state": "verified", "identity": identity}} if identity else {}
        job = AnalysisJob(id=str(uuid.uuid4()), org_id=org, user_id=uid, status=JobStatus.COMPLETED, filename=name,
                          file_path=f"/{name}", file_type="csv", result_metadata=meta)
        db.add(job)
        await db.flush()
        for cents, kind, text in ROWS:
            db.add(Transaction(id=str(uuid.uuid4()), job_id=job.id, transaction_date=DAY, amount_kurus=cents, type=kind,
                               currency="TRY", category="other_expense", description=text, date_is_estimated=False))
        await db.commit()
        return job.id, await append_job(db, job.id)


async def _totals(client, org):
    async with client._maker() as db:
        rows = (await db.execute(select(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org, CanonicalTransaction.ledger_status == ACTIVE))).scalars().all()
    return (sum(r.amount_cents for r in rows if r.direction == "income"), sum(r.amount_cents for r in rows if r.direction == "expense"))


@pytest.mark.asyncio
@pytest.mark.parametrize("first_states, second_states", [(None, IBAN), (IBAN, None)])
async def test_the_later_file_waits_out_of_the_totals_and_asks_one_question(client, first_states, second_states):
    headers, org, uid = await _org(client, f"cift-{str(bool(first_states)).lower()}@x.com")
    await _upload(client, org, uid, first_states, "ilk.csv")
    _, counts = await _upload(client, org, uid, second_states, "ikinci.csv")
    assert counts["new"] == 0 and counts["possible_duplicate"] == len(ROWS)
    assert await _totals(client, org) == (3_456_500, 345_650)          # the first file only: nothing counted twice

    listed = (await client.get("/api/v1/ledger/possible-duplicates", headers=headers)).json()["data"]
    assert {r["reason"] for r in listed} == {"account_not_stated"}
    question = listed[0]["account_question"]
    assert (question["this_file"], question["other_file"]) == ("ikinci.csv", "ilk.csv")
    assert question["this_states_account"] is bool(second_states)
    assert {r["account_question"]["job_id"] for r in listed} == {question["job_id"]}     # one file, one question


@pytest.mark.asyncio
async def test_answering_same_account_adds_nothing_and_another_account_adds_the_rows(client):
    headers, org, uid = await _org(client, "cift-yanit@x.com")
    await _upload(client, org, uid, None, "ilk.csv")
    await _upload(client, org, uid, IBAN, "ikinci.csv")
    ids = [r["id"] for r in (await client.get("/api/v1/ledger/possible-duplicates", headers=headers)).json()["data"]]
    for i in ids:
        assert (await client.post(f"/api/v1/ledger/rows/{i}/resolve", headers=headers, json={"action": "exclude"})).status_code == 200
    assert await _totals(client, org) == (3_456_500, 345_650)

    headers, org, uid = await _org(client, "cift-yanit2@x.com")
    await _upload(client, org, uid, None, "ilk.csv")
    await _upload(client, org, uid, IBAN, "ikinci.csv")
    ids = [r["id"] for r in (await client.get("/api/v1/ledger/possible-duplicates", headers=headers)).json()["data"]]
    for i in ids:
        assert (await client.post(f"/api/v1/ledger/rows/{i}/resolve", headers=headers, json={"action": "keep"})).status_code == 200
    assert await _totals(client, org) == (6_913_000, 691_300)


@pytest.mark.asyncio
async def test_two_stated_accounts_never_wait_for_this_question(client):
    _, org, uid = await _org(client, "cift-iki-iban@x.com")
    await _upload(client, org, uid, IBAN, "a.csv")
    _, other = await _upload(client, org, uid, "iban:TR120006200000000000009999", "b.csv")
    assert other["new"] == len(ROWS) and other["possible_duplicate"] == 0
    _, again = await _upload(client, org, uid, IBAN, "a2.csv")
    assert again["new"] == 0 and again["already"] == len(ROWS)


@pytest.mark.asyncio
async def test_the_preview_counts_the_rows_that_will_wait(client):
    _, org, uid = await _org(client, "cift-onizleme@x.com")
    await _upload(client, org, uid, None, "ilk.csv")
    rows = [{"transaction_date": "2026-12-01", "amount_cents": c, "type": k, "currency": "TRY", "description": d} for c, k, d in ROWS]
    async with client._maker() as db:
        assert await rows_to_wait(db, org, rows, IBAN) == len(ROWS)         # a stated account against one that stated none
        assert await rows_to_wait(db, org, rows, "iban:TR120006200000000000009999") == len(ROWS)
        assert await rows_to_wait(db, org, rows, None) == 0                 # both unstated: the old rule ("already")
        assert await rows_to_wait(db, org, [], IBAN) == 0
        assert POSSIBLE_DUPLICATE == "possible_duplicate"


@pytest.mark.asyncio
async def test_the_result_says_what_is_in_the_totals_and_what_waits(client):
    """Finding 2: "5 kaydedildi" was said of rows that were in no total (held run, or rows waiting for the question)."""
    from app.services.ingest_totals import with_totals

    _, org, uid = await _org(client, "cift-sonuc@x.com")
    ingest = {"rows_read": len(ROWS), "processed": len(ROWS), "held": 0}
    first, _ = await _upload(client, org, uid, None, "ilk.csv")
    second, _ = await _upload(client, org, uid, IBAN, "ikinci.csv")
    async with client._maker() as db:
        one = await with_totals(db, await db.get(AnalysisJob, first), ingest)
        two = await with_totals(db, await db.get(AnalysisJob, second), ingest)
        assert one["totals"] == {"state": "added", "active": 3, "held_duplicates": 0, "excluded": 0, "already": 0}
        assert two["totals"]["active"] == 0 and two["totals"]["held_duplicates"] == 3
        job = await db.get(AnalysisJob, second)
        job.status = JobStatus.AWAITING_REVIEW
        held = await with_totals(db, job, ingest)
        assert held["totals"]["state"] == "awaiting_approval" and held["totals"]["active"] == 0
        assert await with_totals(db, job, None) is None
        assert await with_totals(db, job, {"processed": 2}) == {"processed": 2}     # no row counts: nothing to qualify


def test_the_preview_does_not_call_waiting_rows_new():
    """Finding 2: "Yeni eklenecek 5" next to "Daha önce yüklenmiş olabilir 5" said two things about the same rows."""
    from app.services.account_question import new_rows

    assert new_rows(5, 0, 5) == 0
    assert new_rows(5, 2, 3) == 0
    assert new_rows(5, 1, 0) == 4
    assert new_rows(5, None, 5) is None          # the duplicate check could not run: no number is invented
