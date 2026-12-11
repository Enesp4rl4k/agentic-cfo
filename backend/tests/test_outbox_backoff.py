"""Outbox retry backoff: growing wait, a cap, giving up, and never sending twice."""
from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio

from app.models.alert_preference import AlertPreference
from app.models.outbox_message import FAILED, PENDING, SENT, OutboxMessage
from app.services import outbox
from tests.db_helpers import gecici_oturum


@pytest_asyncio.fixture
async def db():
    import app.models  # noqa: F401

    async with gecici_oturum() as session:
        session.add(AlertPreference(org_id="org-1", email_recipients=json.dumps(["a@x.com"])))
        await session.flush()
        yield session


@pytest.fixture
def sends(monkeypatch):
    calls: list[str] = []
    outcome = {"value": "failed:http_500"}

    async def fake(row):
        calls.append(row.key)
        return outcome["value"]

    monkeypatch.setattr(outbox, "_send", fake)
    return calls, outcome


async def _row(db, **fields: Any) -> OutboxMessage:
    values: dict[str, Any] = {
        "key": f"k-{time.monotonic_ns()}", "org_id": "org-1", "channel": "email", "recipient": "a@x.com",
        "subject": "s", "body": "b", "source": "t", "source_ref": "r", "status": PENDING,
    }
    row = OutboxMessage(**{**values, **fields})
    db.add(row)
    await db.flush()
    return row


def test_the_wait_doubles_and_stops_at_the_cap():
    minutes = [outbox.retry_delay(n).total_seconds() / 60 for n in range(1, 9)]
    assert minutes == [5, 10, 20, 30, 30, 30, 30, 30]


async def test_a_failure_schedules_the_next_try_and_a_not_yet_due_row_is_skipped(db, sends):
    calls, _ = sends
    row = await _row(db)
    before = datetime.now(UTC)
    assert (await outbox.deliver_pending(db))["retry"] == 1
    assert row.status == PENDING and row.attempts == 1
    wait = row.next_attempt_at.replace(tzinfo=UTC) - before
    assert timedelta(minutes=4, seconds=59) <= wait <= timedelta(minutes=5, seconds=5)
    # The next pass, a moment later, does not touch it.
    assert await outbox.deliver_pending(db) == {"sent": 0, "failed": 0, "retry": 0}
    assert len(calls) == 1 and row.attempts == 1


async def test_a_due_row_is_tried_again_with_a_longer_wait(db, sends):
    calls, _ = sends
    row = await _row(db, attempts=1, next_attempt_at=datetime.now(UTC) - timedelta(seconds=1))
    await outbox.deliver_pending(db)
    assert len(calls) == 1 and row.attempts == 2
    wait = row.next_attempt_at.replace(tzinfo=UTC) - datetime.now(UTC)
    assert timedelta(minutes=9) < wait <= timedelta(minutes=10)


async def test_the_fifth_failure_gives_up_and_nothing_is_sent_after_it(db, sends):
    calls, _ = sends
    row = await _row(db, attempts=outbox.MAX_ATTEMPTS - 1, next_attempt_at=datetime.now(UTC) - timedelta(seconds=1))
    assert (await outbox.deliver_pending(db))["failed"] == 1
    assert row.status == FAILED and row.attempts == outbox.MAX_ATTEMPTS and row.last_error == "http_500"
    await outbox.deliver_pending(db)
    assert len(calls) == 1


async def test_a_sent_row_is_never_sent_again(db, sends):
    calls, outcome = sends
    outcome["value"] = "sent"
    row = await _row(db, attempts=2, next_attempt_at=datetime.now(UTC) - timedelta(seconds=1))
    await outbox.deliver_pending(db)
    await outbox.deliver_pending(db)
    assert row.status == SENT and row.next_attempt_at is None and len(calls) == 1
