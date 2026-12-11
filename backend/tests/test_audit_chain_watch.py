"""The nightly check of the erasure proof chain: clean run is recorded, a broken link alerts once per day."""
from __future__ import annotations

from datetime import UTC, datetime

import pytest_asyncio
from sqlalchemy import select

import app.database as database
from app import scheduler
from app.config import get_settings
from app.models.erasure_record import OrgErasureRecord
from app.models.job_run import DONE, ScheduledJobRun
from app.models.outbox_message import OutboxMessage
from app.services import audit_chain_watch as watch
from app.services import mail_capability
from app.services.org_erasure import GENESIS_HASH, _chain_hash, record_payload, verify_chain
from tests.api_helpers import bellek_istemcisi

DAY = datetime(2026, 12, 12, 4, 20, tzinfo=UTC)


@pytest_asyncio.fixture
async def client(monkeypatch):
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "engine", lambda: None)
        monkeypatch.setattr(database, "get_session_factory", lambda _e: c._maker)
        monkeypatch.setattr(get_settings(), "platform_operator_emails", "ops@tiphys.io, ops2@tiphys.io")
        monkeypatch.setattr(mail_capability, "delivery", lambda: "smtp")
        yield c


async def _chain(client, n: int) -> None:
    prev = GENESIS_HASH
    async with client._maker() as db:
        for seq in range(1, n + 1):
            rec = OrgErasureRecord(
                seq=seq, org_hash="h" * 64, mode="anonymise", requested_by_hash=None, confirmed_by_hash=None,
                executed_at=datetime(2026, 12, 1, tzinfo=UTC), counts={"users": {"deleted": seq}},
                prev_hash=prev, record_hash="x",
            )
            rec.record_hash = _chain_hash(prev, record_payload(rec))
            prev = rec.record_hash
            db.add(rec)
        await db.commit()


async def _tamper(client, seq: int) -> None:
    async with client._maker() as db:
        rec = (await db.execute(select(OrgErasureRecord).where(OrgErasureRecord.seq == seq))).scalar_one()
        rec.counts = {"users": {"deleted": 999}}
        await db.commit()


async def _alerts(client) -> list[OutboxMessage]:
    async with client._maker() as db:
        return list((await db.execute(select(OutboxMessage).where(OutboxMessage.kind == "operator_alert"))).scalars())


async def test_a_clean_chain_is_recorded_done_and_sends_nothing(client):
    await _chain(client, 5)
    assert await watch.run_audit_chain_check(DAY) == "done"
    assert await _alerts(client) == []
    async with client._maker() as db:
        runs = (await db.execute(select(ScheduledJobRun).where(ScheduledJobRun.job == "audit_chain_verify"))).scalars().all()
    assert [(r.period, r.status) for r in runs] == [("2026-12-12", DONE)]


async def test_a_broken_link_alerts_each_operator_once_per_day_without_personal_data(client):
    await _chain(client, 12)
    await _tamper(client, 3)
    assert await watch.run_audit_chain_check(DAY) == "done"
    assert await watch.run_audit_chain_check(DAY) == "skipped"  # same day: the ledger already has it
    sent = await _alerts(client)
    assert len(sent) == 2 and {m.recipient for m in sent} == {"ops@tiphys.io", "ops2@tiphys.io"}
    body = sent[0].body
    assert "Silme kanıtı zincirinde" in body and "3" in body
    # a link edited in place breaks its own hash and only that one (the next record still chains to its stored hash)
    assert "h" * 64 not in body


async def test_the_next_day_alerts_again(client):
    await _chain(client, 3)
    await _tamper(client, 2)
    await watch.run_audit_chain_check(DAY)
    await watch.run_audit_chain_check(datetime(2026, 12, 13, 4, 20, tzinfo=UTC))
    assert len(await _alerts(client)) == 4


async def test_batching_gives_the_same_answer_as_one_read(client):
    await _chain(client, 25)
    await _tamper(client, 7)
    await _tamper(client, 21)
    async with client._maker() as db:
        assert await watch.verify_chain_batched(db, batch=4) == await verify_chain(db) == [7, 21]


def test_the_job_is_scheduled_nightly_and_safe_without_the_lock(monkeypatch):
    monkeypatch.setattr(scheduler, "_scheduler", None)
    try:
        job = scheduler.get_scheduler().get_job("audit_chain_verify")
        assert job is not None and job.misfire_grace_time >= 60
        fields = {f.name: str(f) for f in job.trigger.fields}
        assert fields["hour"] == "4" and fields["minute"] == "20"
    finally:
        scheduler._scheduler = None
    assert "audit_chain_verify" in scheduler._SAFE_WITHOUT_LOCK
