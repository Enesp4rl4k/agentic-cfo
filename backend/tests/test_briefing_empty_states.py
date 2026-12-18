"""A briefing says "balanced" only when it was computed, and a briefing with nothing to answer cannot be answered.

Pilot audit finding 2: a company with no data was shown "Bu hafta nakit durumu dengeli seyrediyor" as a
recommended action with Yaptım / Ertele / Gerek Yok, and answering it wrote a decision about nothing.
Finding 9: the same page, opened while an upload's ledger write was still running, read "no balance".
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest_asyncio
from sqlalchemy import select

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision import Decision
from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from app.services import review_continuation as rc
from app.services.briefing_delivery import enqueue_briefing_emails
from app.services.monday_briefing import assemble_monday_briefing
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload

ANCHOR = date(2025, 2, 1)
NOW = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _briefing(client, org_id: str):
    async with client._maker() as db:
        return await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)


async def _records(client, org_id: str) -> tuple[int, int]:
    async with client._maker() as db:
        logs = (await db.execute(select(DecisionLog).where(DecisionLog.org_id == org_id))).scalars().all()
        stated = (await db.execute(select(Decision).where(Decision.org_id == org_id))).scalars().all()
        return len(logs), len(stated)


def _no_calm(b) -> None:
    text = " ".join([b.full_text, b.action_title, b.action_detail, b.sentence_action]).lower()
    assert "dengeli" not in text and "açığı görünmüyor" not in text
    assert b.action_type == "none" and b.action_title == "" and b.action_amount_cents == 0


async def test_no_data_says_not_enough_data_and_proposes_nothing(client):
    _, org_id, _ = await kullanici(client, "bos@example.com")
    b = await _briefing(client, org_id)
    assert (b.has_data, b.state, b.balance_known) == (False, "no_data", False)
    _no_calm(b)
    assert "henüz veri yok" in b.sentence_radar and "yüklendikten sonra" in b.sentence_action
    assert b.upload_path == "/baglan" and b.runway_line == ""


async def test_respond_is_refused_for_an_empty_company_and_writes_no_record(client):
    headers, org_id, _ = await kullanici(client, "bos2@example.com")
    await upload(client, org_id, filename="bos.csv")  # a completed analysis with no rows: the audit's case
    r = await client.get("/api/v1/briefing/monday?anchor_date=2025-02-01", headers=headers)
    data = r.json()["data"]
    assert (data["has_data"], data["action_type"], data["state"]) == (False, "none", "no_data")
    r = await client.post(
        "/api/v1/briefing/monday/respond", headers=headers,
        json={"response": "done", "anchor_date": "2025-02-01", "fingerprint": data["fingerprint"]},
    )
    assert r.status_code == 409 and "yanıtlanacak bir eylem yok" in r.text
    assert await _records(client, org_id) == (0, 0)


async def test_balance_only_is_computed_and_may_say_calm(client):
    _, org_id, _ = await kullanici(client, "hesapli@example.com")
    await upload(client, org_id, {"amount_cents": 80_000_00, "transaction_date": "2025-01-31", "type": "income"},
                 meta=statement("2025-01-31", 80_000_00))
    b = await _briefing(client, org_id)
    assert (b.state, b.action_type, b.upload_path) == ("computed", "monitor", None)
    assert "nakit açığı görünmüyor" in b.action_detail


async def test_items_without_a_proven_balance_never_say_calm(client):
    _, org_id, _ = await kullanici(client, "bakiyesiz@example.com")
    await upload(client, org_id, filename="a.csv")
    async with client._maker() as db:
        db.add(OpenItem(org_id=org_id, direction="payable", document_id="P1", counterparty="X A.Ş.",
                        amount_cents=5_000_00, issue_date=date(2025, 1, 10), due_date=date(2025, 2, 4)))
        await db.commit()
    b = await _briefing(client, org_id)
    assert (b.has_data, b.state, b.balance_known) == (True, "no_balance", False)
    _no_calm(b)
    assert b.upload_path == "/baglan" and "bakiyeniz bilinmiyor" in b.sentence_radar


async def test_a_stale_balance_gets_no_calm_verdict(client):
    _, org_id, _ = await kullanici(client, "eski@example.com")
    await upload(client, org_id, {"amount_cents": 80_000_00, "transaction_date": "2024-06-30", "type": "income"},
                 meta=statement("2024-06-30", 80_000_00))
    b = await _briefing(client, org_id)
    assert (b.state, b.balance_stale) == ("stale_balance", True)
    _no_calm(b)
    assert "yargı verilmiyor" in b.full_text


async def test_several_currencies_and_none_chosen_gets_no_calm_verdict(client):
    _, org_id, _ = await kullanici(client, "doviz@example.com")
    await upload(client, org_id,
                 {"amount_cents": 80_000_00, "transaction_date": "2025-01-31", "type": "income"},
                 {"amount_cents": 50_000_00, "transaction_date": "2025-01-30", "type": "income", "currency": "USD"},
                 meta=statement("2025-01-31", 80_000_00))
    b = await _briefing(client, org_id)
    assert b.state == "currency_unconfirmed"
    _no_calm(b)


async def test_an_empty_company_is_not_emailed_a_briefing(client):
    _, org_id, _ = await kullanici(client, "mail@example.com")
    b = await _briefing(client, org_id)
    async with client._maker() as db:
        assert await enqueue_briefing_emails(db, org_id, b, anchor_date=ANCHOR) == []


# --- finding 9: the ledger write that follows "completed" ------------------------------------------------------

def _meta(devam: str | None, **review) -> dict:
    return {"review": {"devam": devam, **review}} if devam else {}


def test_a_requested_continuation_is_pending_until_it_is_done_or_stuck():
    fresh = NOW - timedelta(minutes=2)
    assert rc.devam_asamasi(_meta("bekliyor", devam_istendi=fresh.isoformat()), NOW) == "bekliyor"
    assert rc.devam_asamasi(_meta("calisiyor", devam_basladi=fresh.isoformat()), NOW) == "bekliyor"
    assert rc.devam_asamasi(_meta("tamam"), NOW) is None
    assert rc.devam_asamasi({}, NOW) is None


def test_a_failed_or_lost_continuation_is_stuck_not_updating_for_ever():
    old = (NOW - timedelta(hours=1)).isoformat()
    # A failed run goes back to "bekliyor" and keeps its old request time; a crashed run stays "calisiyor".
    assert rc.devam_asamasi(_meta("bekliyor", devam_istendi=old), NOW) == "takildi"
    assert rc.devam_asamasi(_meta("calisiyor", devam_basladi=old), NOW) == "takildi"


async def _job(client, org_id: str, meta: dict) -> str:
    async with client._maker() as db:
        job = AnalysisJob(filename="x.csv", file_path="/x.csv", file_type="csv", org_id=org_id,
                          status=JobStatus.COMPLETED, result_metadata=meta)
        db.add(job)
        await db.commit()
        return job.id


async def _set_updated(client, job_id: str, when: datetime) -> None:
    async with client._maker() as db:
        (await db.get(AnalysisJob, job_id)).updated_at = when
        await db.commit()


async def test_company_flag_pending_done_and_stuck(client):
    _, org_id, _ = await kullanici(client, "bayrak@example.com")
    _, other_org, _ = await kullanici(client, "baska@example.com")
    async with client._maker() as db:
        assert await rc.sirket_defter_durumu(db, org_id, NOW) is None
    done = await _job(client, org_id, _meta("tamam"))
    other = await _job(client, other_org, _meta("bekliyor", devam_istendi=NOW.isoformat()))
    for j in (done, other):
        await _set_updated(client, j, NOW)
    async with client._maker() as db:
        assert await rc.sirket_defter_durumu(db, org_id, NOW) is None  # done; another company's job is not ours
    pending = await _job(client, org_id, _meta("bekliyor", devam_istendi=(NOW - timedelta(minutes=1)).isoformat()))
    await _set_updated(client, pending, NOW)
    async with client._maker() as db:
        assert await rc.sirket_defter_durumu(db, org_id, NOW) == "guncelleniyor"
    # the same job a while later, nothing finished it: stuck, no longer "updating"
    async with client._maker() as db:
        assert await rc.sirket_defter_durumu(db, org_id, NOW + timedelta(minutes=30)) == "takildi"


async def test_the_flag_is_on_radar_summary_and_briefing_and_an_empty_company_says_updating(client):
    headers, org_id, _ = await kullanici(client, "uc@example.com")
    now = datetime.now(UTC)  # the endpoints read the clock themselves
    await _job(client, org_id, _meta("bekliyor", devam_istendi=now.isoformat()))
    for path in ("/api/v1/ledger/cash-radar", "/api/v1/ledger/summary", "/api/v1/briefing/monday"):
        r = await client.get(path, headers=headers)
        assert r.json()["data"]["ledger_update"] == "guncelleniyor", path
    b = (await client.get("/api/v1/briefing/monday", headers=headers)).json()["data"]
    assert b["state"] == "ledger_updating" and b["action_type"] == "none" and "deftere yazılıyor" in b["full_text"]
    a = (await client.get("/api/v1/analyses/held", headers=headers))
    assert a.status_code == 200
