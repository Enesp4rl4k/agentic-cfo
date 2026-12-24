"""`/ready` reads the outbox heartbeat as "the scheduler is alive": only the scheduler's own job may write it."""
from __future__ import annotations

from typing import Any

import pytest

from app import scheduler
from app.core import heartbeat
from app.services import outbox
from tests.db_helpers import gecici_oturum


@pytest.fixture
def beats(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    written: list[str] = []

    async def fake(name: str) -> None:
        written.append(name)

    monkeypatch.setattr(heartbeat, "beat", fake)
    return written


async def test_a_delivery_outside_the_scheduler_writes_no_heartbeat(beats: list[str]) -> None:
    import app.models  # noqa: F401

    async with gecici_oturum() as db:
        await outbox.deliver_pending(db)  # what a request's kick and the operator scripts run
    assert beats == []


async def test_the_scheduler_job_beats_even_when_delivery_then_fails(
    beats: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(db: Any) -> None:
        raise RuntimeError("database down")

    monkeypatch.setattr(outbox, "deliver_pending", broken)
    with pytest.raises(RuntimeError):
        await scheduler._deliver_outbox()
    assert beats == ["outbox_pass"]
