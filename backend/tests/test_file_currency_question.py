# ruff: noqa: F811
"""A statement without a currency column: ONE question for the file ("Bu dosyadaki 27 satır TRY mi?"), the rows released
together as that person's decision, and the sentences that promised more than the product did.

The rows are produced by the real ingest (`_upload`); where the sheet itself mentions a currency the payload is the one
`ingest.hold.resolve_currency` writes ("satırlar: TRY").
"""
from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision import Decision
from app.models.held_transaction import HeldTransaction
from app.models.organization import Organization
from app.models.transaction import Transaction
from tests.api_helpers import kullanici
from tests.test_ingest_no_silent_defaults import (  # noqa: F401  (a fixture, reused below)
    GOOD,
    _upload,
    ortam,
)

pytestmark = pytest.mark.real_currency

Q = "/api/v1/held-rows/currency-questions"
ANSWER = "/api/v1/held-rows/file-currency"


@pytest_asyncio.fixture
async def env(ortam):
    yield ortam


async def uploaded(env, monkeypatch, email: str):
    client, tmp_path = env
    headers, org_id, user_id = await kullanici(client, email)
    job_id, _ = await _upload(client, tmp_path, monkeypatch, GOOD, org_id)
    return client, headers, org_id, user_id, job_id


async def mention(client, job_id: str, *codes: str) -> None:
    """The sheet writes `codes` next to the rows (`satırlar: TRY/USD`): what `resolve_currency` leaves on a held row."""
    async with client._maker() as db:
        for row in (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars():
            payload = dict(row.payload)
            payload.update(currency=None, currency_unreadable=f"satırlar: {'/'.join(codes)}", hold_reasons=["currency_unreadable"])
            row.payload = payload
        await db.commit()


async def job_status(client, job_id: str) -> str:
    async with client._maker() as db:
        return str((await db.get(AnalysisJob, job_id)).status)


async def waiting(client, job_id: str) -> int:
    async with client._maker() as db:
        return len((await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id, HeldTransaction.status == "pending"))).scalars().all())


async def test_a_file_with_no_currency_is_one_question_and_the_answer_releases_every_row_as_that_persons_decision(env, monkeypatch):
    client, headers, org_id, user_id, job_id = await uploaded(env, monkeypatch, "d1@x.com")
    asked = (await client.get(Q, headers=headers)).json()["data"]["files"]
    assert asked == [{"job_id": job_id, "filename": "belge.csv", "rows": 2, "mentioned": [], "answerable": True,
                      "suggested": None, "fixed": False}]
    assert await job_status(client, job_id) == JobStatus.AWAITING_REVIEW

    res = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "currency": "try"})
    data = res.json()["data"]
    assert res.status_code == 200 and data["resolved"] == 2 and data["still_waiting"] == 0 and data["still_waiting_in_file"] == 0
    async with client._maker() as db:
        txs = (await db.execute(select(Transaction).where(Transaction.job_id == job_id))).scalars().all()
        decisions = [d for d in (await db.execute(select(Decision))).scalars() if d.kind == "held_row_resolution"]
        org = await db.get(Organization, org_id)
    assert {(t.currency, bool(t.currency_assumed)) for t in txs} == {("TRY", False)}     # a person said it: not "assumed"
    assert len(decisions) == 2 and {d.decided_by for d in decisions} == {user_id} and {d.decided_via for d in decisions} == {"human"}
    assert {d.reason for d in decisions} == {"dosya para birimi: TRY"}
    assert org.base_currency_confirmed_at is None                       # the company currency is a decision of its own
    # AFTER THE LAST ROW: the run that waited for nothing else is complete; no second approval for it.
    assert await job_status(client, job_id) == JobStatus.COMPLETED
    assert (await client.get(Q, headers=headers)).json()["data"]["files"] == []


async def test_a_sheet_that_names_one_currency_offers_that_one_and_refuses_another(env, monkeypatch):
    client, headers, _, _, job_id = await uploaded(env, monkeypatch, "d2@x.com")
    await mention(client, job_id, "TRY")
    asked = (await client.get(Q, headers=headers)).json()["data"]["files"][0]
    assert (asked["mentioned"], asked["suggested"], asked["fixed"], asked["answerable"]) == (["TRY"], "TRY", True, True)
    refused = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "currency": "USD"})
    assert refused.status_code == 422 and "TRY anılıyor" in refused.json()["error"]
    assert await waiting(client, job_id) == 2
    ok = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "currency": "TRY"})
    assert ok.status_code == 200 and ok.json()["data"]["resolved"] == 2 and await waiting(client, job_id) == 0


async def test_a_file_that_mentions_two_currencies_still_asks_row_by_row(env, monkeypatch):
    client, headers, _, _, job_id = await uploaded(env, monkeypatch, "d3@x.com")
    await mention(client, job_id, "TRY", "USD")
    asked = (await client.get(Q, headers=headers)).json()["data"]["files"][0]
    assert asked["answerable"] is False and asked["mentioned"] == ["TRY", "USD"] and asked["suggested"] is None
    for code in ("TRY", "USD"):
        res = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "currency": code})
        assert res.status_code == 422 and "tek cevap verilemez" in res.json()["error"]
    # Confirming the company currency does not release them either: the sheet names another currency too.
    await client.post("/api/v1/org/base-currency", json={"currency": "TRY"}, headers=headers)
    assert await waiting(client, job_id) == 2 and await job_status(client, job_id) == JobStatus.AWAITING_REVIEW


async def test_confirming_the_company_currency_now_releases_rows_whose_sheet_names_that_currency(env, monkeypatch):
    """The reported bug: the sentence promised it and `fill_currency` skipped `currency_unreadable` rows."""
    client, headers, _, _, job_id = await uploaded(env, monkeypatch, "d4@x.com")
    await mention(client, job_id, "TRY")
    done = await client.post("/api/v1/org/base-currency", json={"currency": "TRY"}, headers=headers)
    assert done.status_code == 200 and done.json()["data"]["released"]["resolved"] == 2, done.text
    assert await waiting(client, job_id) == 0 and await job_status(client, job_id) == JobStatus.COMPLETED


async def test_company_currency_other_than_the_one_the_sheet_names_keeps_the_rows_waiting(env, monkeypatch):
    client, headers, _, _, job_id = await uploaded(env, monkeypatch, "d5@x.com")
    await mention(client, job_id, "TRY")
    await client.post("/api/v1/org/base-currency", json={"currency": "EUR"}, headers=headers)
    assert await waiting(client, job_id) == 2


async def test_a_row_with_another_open_question_gets_the_currency_but_keeps_waiting_and_the_run_stays_held(env, monkeypatch):
    client, headers, _org, _, job_id = await uploaded(env, monkeypatch, "d6@x.com")
    async with client._maker() as db:
        rows = (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id).order_by(HeldTransaction.id))).scalars().all()
        payload: dict[str, Any] = dict(rows[0].payload)
        payload.update(date_unreadable=True, hold_reasons=["currency_unknown", "date_unreadable"], transaction_date=None)
        rows[0].payload = payload
        await db.commit()
    res = await client.post(ANSWER, headers=headers, json={"job_id": job_id, "currency": "TRY"})
    assert res.status_code == 200, res.text
    assert res.json()["data"]["resolved"] == 1 and res.json()["data"]["still_waiting_in_file"] == 1
    assert await job_status(client, job_id) == JobStatus.AWAITING_REVIEW        # a row still waits: its question stays


async def test_the_last_row_decided_by_hand_completes_a_run_that_waited_for_nothing_else(env, monkeypatch):
    client, headers, _, _, job_id = await uploaded(env, monkeypatch, "d7@x.com")
    async with client._maker() as db:
        ids = [r.id for r in (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id).order_by(HeldTransaction.id))).scalars()]
    first = await client.post("/api/v1/held-rows/release", headers=headers, json={"ids": [ids[0]], "corrections": {ids[0]: {"currency": "TRY"}}})
    assert first.status_code == 200 and await job_status(client, job_id) == JobStatus.AWAITING_REVIEW   # one row still waits
    last = await client.post("/api/v1/held-rows/release", headers=headers, json={"ids": [ids[1]], "corrections": {ids[1]: {"currency": "TRY"}}})
    assert last.status_code == 200 and await job_status(client, job_id) == JobStatus.COMPLETED


async def test_another_organisations_file_is_not_found(env, monkeypatch):
    client, _headers, _, _, job_id = await uploaded(env, monkeypatch, "d8@x.com")
    other, _, _ = await kullanici(client, "d9@x.com")
    assert (await client.post(ANSWER, headers=other, json={"job_id": job_id, "currency": "TRY"})).status_code == 404
    assert await waiting(client, job_id) == 2


async def test_the_dialog_never_says_x_instead_of_y_when_the_company_never_chose_x(env, monkeypatch):
    """Rehearsal: the owner never chose USD, the ledger only happened to hold a USD statement."""
    from app.services import base_currency

    client, headers, _, _, _ = await uploaded(env, monkeypatch, "d10@x.com")

    async def ledger_holds_usd(db, org_id, code):
        return "USD", 3

    from app.api import held_rows as api

    monkeypatch.setattr(base_currency, "rows_left_out_by_change", ledger_holds_usd)
    monkeypatch.setattr(api, "rows_left_out_by_change", ledger_holds_usd)
    res = await client.post("/api/v1/org/base-currency", json={"currency": "TRY"}, headers=headers)
    detail = res.json()["details"]
    assert res.status_code == 409 and detail["from_confirmed"] is False
    assert "yerine" not in detail["message"] and "henüz seçilmedi" in detail["message"] and "3 kayıt" in detail["message"]
    asked = (await client.get("/api/v1/org/base-currency?to=TRY", headers=headers)).json()["data"]["change"]
    assert asked["from"] == "USD" and asked["from_confirmed"] is False

    await client.post("/api/v1/org/base-currency", json={"currency": "USD", "acknowledge_change": True}, headers=headers)
    chosen = await client.post("/api/v1/org/base-currency", json={"currency": "TRY"}, headers=headers)
    assert chosen.status_code == 409 and "USD yerine TRY" in chosen.json()["error"] and chosen.json()["details"]["from_confirmed"] is True
