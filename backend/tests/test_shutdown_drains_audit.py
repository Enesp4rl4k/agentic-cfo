"""A clean shutdown writes the audit rows still in flight before the database engine goes.

`AuditLogMiddleware` answers the request first and writes its row in a background task (`spawn(..., name="audit-log")`);
the model-call ledger does the same (`llm-call-log`). The lifespan's shutdown stopped the scheduler and disposed the
engine without waiting for them, and the event loop then cancelled whatever was left: the last mutating requests before
a deploy left no audit row, and nothing said so (a cancelled task logs nothing).
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

import pytest

from app.core import background


class _Conn:
    async def run_sync(self, fn: Any, *args: Any) -> None:
        return None


class _Engine:
    def __init__(self) -> None:
        self.disposed = False
        self.written_before_dispose: list[str] | None = None
        self.written: list[str] = []

    @asynccontextmanager
    async def begin(self):
        yield _Conn()

    async def dispose(self) -> None:
        self.disposed = True
        self.written_before_dispose = list(self.written)


def _quiet_lifespan(monkeypatch, engine: _Engine) -> None:
    import app.agents.checkpointer as checkpointer
    import app.core.schema_guard as schema_guard
    import app.database as database
    import app.scheduler as scheduler
    from app.services import monday_email_queue

    async def schema_ok(settings: Any) -> None:
        return None

    monkeypatch.setattr(database, "engine", lambda: engine)
    monkeypatch.setattr(scheduler, "start_scheduler", lambda role: None)
    monkeypatch.setattr(scheduler, "stop_scheduler", lambda: None)
    monkeypatch.setattr(monday_email_queue, "register", lambda role: None)
    monkeypatch.setattr(checkpointer, "verify_checkpointer", lambda: None)
    monkeypatch.setattr(schema_guard, "enforce_schema_at_startup", schema_ok)


async def test_the_api_shutdown_waits_for_the_audit_rows_in_flight(monkeypatch) -> None:
    from app import main

    engine = _Engine()
    _quiet_lifespan(monkeypatch, engine)

    async def write(row: str) -> None:
        await asyncio.sleep(0.05)          # the commit's round trip
        assert not engine.disposed, "the engine was disposed under an audit write"
        engine.written.append(row)

    async with main.lifespan(main.app):
        tasks = [background.spawn(write("audit"), name="audit-log"), background.spawn(write("llm"), name="llm-call-log")]
    assert sorted(engine.written_before_dispose or []) == ["audit", "llm"]
    assert all(t.done() and not t.cancelled() for t in tasks)


async def test_drain_waits_only_for_record_tasks_and_never_past_its_limit(caplog) -> None:
    done: list[str] = []

    async def work(name: str, seconds: float) -> None:
        await asyncio.sleep(seconds)
        done.append(name)

    quick = background.spawn(work("audit", 0.02), name="audit-log")
    job = background.spawn(work("job", 30), name="agent-job-1")        # minutes of work: shutdown does not wait for it
    try:
        assert await asyncio.wait_for(background.drain(timeout=5), 2) == 0
        assert done == ["audit"] and quick.done() and not job.done()

        stuck = background.spawn(work("stuck", 30), name="audit-log")
        with caplog.at_level(logging.ERROR, logger="app.core.background"):
            assert await background.drain(timeout=0.05) == 1           # said, not silent
        assert any("audit-log" in r.getMessage() for r in caplog.records)
        stuck.cancel()
    finally:
        job.cancel()
        await asyncio.wait([job], timeout=1)
    assert await background.drain(timeout=0.05) == 0                   # nothing in flight: returns at once


@pytest.mark.parametrize("worker", ["WorkerSettings", "MaintenanceWorkerSettings"])
async def test_the_worker_shutdown_drains_too(monkeypatch, worker) -> None:
    import app.scheduler as scheduler
    import app.worker as worker_module

    monkeypatch.setattr(scheduler, "stop_scheduler", lambda: None)
    written: list[str] = []

    async def write() -> None:
        await asyncio.sleep(0.05)
        written.append("llm")

    background.spawn(write(), name="llm-call-log")
    await getattr(worker_module, worker).on_shutdown({})
    assert written == ["llm"]


@pytest.mark.parametrize("name", ["audit-log", "llm-call-log"])
def test_the_record_task_names_are_the_ones_the_writers_use(name: str) -> None:
    """`drain` selects by task name: a renamed writer would silently stop being waited for."""
    from pathlib import Path

    app_dir = Path(background.__file__).resolve().parents[1]
    source = (app_dir / "middleware" / "audit.py").read_text(encoding="utf-8") + (
        app_dir / "platform" / "llm_egress" / "audit.py").read_text(encoding="utf-8")
    assert name in background.RECORD_TASKS and f'name="{name}"' in source
