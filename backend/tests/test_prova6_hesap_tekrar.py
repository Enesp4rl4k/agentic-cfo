"""Pilot rehearsal 6, finding 6: the duplicate rule is judged within one account.

The same date, description and amount in the statements of two DIFFERENT IBANs are two payments; in the SAME IBAN's
statement uploaded twice they are one. With no account stated, the rule stays what it was (by the rows alone)."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.transaction import Transaction
from app.services.duplicate_upload import adds_no_rows
from app.services.ledger import append_job
from tests.test_ledger_category_correction import _org

IBAN_A, IBAN_B = "iban:TR330006100519786457841326", "iban:TR120006200000000000009999"
DAY = datetime(2026, 3, 3, tzinfo=UTC)


async def _statement(client, org, uid, identity, *, rows=((50_000, "expense", "KIRA MART"), (120_000, "income", "SATIS 17"))):
    async with client._maker() as db:
        meta = {"balance_proof": {"state": "unverified", "identity": identity}} if identity else {}
        job = AnalysisJob(id=str(uuid.uuid4()), org_id=org, user_id=uid, status=JobStatus.COMPLETED, filename="e.csv",
                          file_path="/e.csv", file_type="csv", result_metadata=meta)
        db.add(job)
        await db.flush()
        for cents, kind, text in rows:
            db.add(Transaction(id=str(uuid.uuid4()), job_id=job.id, transaction_date=DAY, amount_kurus=cents, type=kind,
                               currency="TRY", category="other_expense", description=text, date_is_estimated=False))
        await db.commit()
        return await append_job(db, job.id)


@pytest.mark.asyncio
async def test_the_same_rows_of_another_iban_are_added(client):
    _, org, uid = await _org(client, "hesap-b@x.com")
    first = await _statement(client, org, uid, IBAN_A)
    second = await _statement(client, org, uid, IBAN_B)
    assert (first["new"], second["new"]) == (2, 2), (first, second)
    assert second["already"] == 0 and second["possible_duplicate"] == 0


@pytest.mark.asyncio
async def test_the_same_iban_uploaded_again_adds_nothing(client):
    _, org, uid = await _org(client, "hesap-a@x.com")
    await _statement(client, org, uid, IBAN_A)
    again = await _statement(client, org, uid, IBAN_A)
    assert again["new"] == 0 and again["already"] == 2


@pytest.mark.asyncio
async def test_with_no_account_stated_the_old_rule_stands(client):
    _, org, uid = await _org(client, "hesap-yok@x.com")
    await _statement(client, org, uid, None)
    again = await _statement(client, org, uid, None)
    assert again["new"] == 0 and again["already"] == 2


@pytest.mark.asyncio
async def test_the_preview_and_the_end_of_run_check_judge_by_account(client):
    from app.api.veri_onizleme import _tekrarlar

    _, org, uid = await _org(client, "hesap-onizleme@x.com")
    await _statement(client, org, uid, IBAN_A)
    rows = [{"transaction_date": "2026-03-03", "amount_cents": 50_000, "type": "expense", "currency": "TRY",
             "description": "KIRA MART"}]
    async with client._maker() as db:
        assert await _tekrarlar(db, org, rows, IBAN_A) == 1
        assert await _tekrarlar(db, org, rows, IBAN_B) == 0
        assert await _tekrarlar(db, org, rows, None) == 0       # a stated account is not "the same" as none stated
        assert await adds_no_rows(db, org, rows, IBAN_A) is True
        assert await adds_no_rows(db, org, rows, IBAN_B) is False


def test_the_preview_says_when_no_account_is_stated():
    from app.api.veri_onizleme import _uyarilar

    p = {"para": {"belirtilmemis_satir": 0}, "mutabakat": [], "bekleyen": {"sorunlar": []},
         "sayilar": {"olasi_mukerrer": 0, "hesaplanamayan": 0, "tekrar": 3, "kabul": 5, "bekleyen": 0},
         "sutun_kararlari": [], "hesap": {"bilinen": False, "ipucu": None}}

    class _H:
        mt940 = None
        tablolar = 1
    kodlar = [u["kod"] for u in _uyarilar(p, _H(), {})]
    assert "hesap_bilinmiyor_tekrar" in kodlar
    p["hesap"] = {"bilinen": True, "ipucu": "IBAN ****1326"}
    assert "hesap_bilinmiyor_tekrar" not in [u["kod"] for u in _uyarilar(p, _H(), {})]
