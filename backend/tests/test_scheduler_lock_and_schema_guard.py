"""Readiness 6.2 (the scheduler lock with Redis down) and 2.3 (the API refuses a stale schema)."""
from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

import app.core.redis_client as redis_client
from app import scheduler
from app.core import degraded, schema_guard
from app.core.preflight import SchemaState


class _Redis:
    def __init__(self, *, fail: bool = False, acquire: bool = True) -> None:
        self.fail, self.acquire = fail, acquire

    async def set(self, *_a, **_k):
        if self.fail:
            raise ConnectionError("down")
        return True if self.acquire else None


def _setup(monkeypatch, *, client, expected: bool):
    async def get_redis():
        return client

    monkeypatch.setattr(redis_client, "get_redis", get_redis)
    monkeypatch.setattr(redis_client, "mark_unavailable", lambda _e=None: None)
    monkeypatch.setattr(scheduler, "_redis_expected", lambda: expected)
    degraded.reset()
    calls: list[str] = []

    async def job():
        calls.append("ran")

    return job, calls


@pytest.mark.asyncio
async def test_redis_down_unsafe_job_is_skipped_and_marked(monkeypatch, caplog):
    job, calls = _setup(monkeypatch, client=_Redis(fail=True), expected=True)
    with caplog.at_level(logging.WARNING):
        await scheduler._exclusive(job, "daily_erp_sync")()
    assert calls == []
    assert degraded.counts() == {"scheduler.lock_unavailable.daily_erp_sync": 1}
    assert "fail closed" in caplog.text


@pytest.mark.asyncio
async def test_redis_in_cooldown_unsafe_job_is_skipped(monkeypatch):
    job, calls = _setup(monkeypatch, client=None, expected=True)
    await scheduler._exclusive(job, "erasure_executor")()
    assert calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("name", sorted(scheduler._SAFE_WITHOUT_LOCK))
async def test_redis_down_ledger_and_outbox_jobs_still_run(monkeypatch, name):
    job, calls = _setup(monkeypatch, client=_Redis(fail=True), expected=True)
    await scheduler._exclusive(job, name)()
    assert calls == ["ran"]
    assert degraded.counts() == {}


@pytest.mark.asyncio
async def test_no_broker_by_design_runs_locally(monkeypatch):
    job, calls = _setup(monkeypatch, client=None, expected=False)
    await scheduler._exclusive(job, "daily_erp_sync")()
    assert calls == ["ran"]


@pytest.mark.asyncio
async def test_lock_held_elsewhere_skips_and_lock_won_runs(monkeypatch):
    job, calls = _setup(monkeypatch, client=_Redis(acquire=False), expected=True)
    await scheduler._exclusive(job, "outbox_delivery")()
    assert calls == []
    job, calls = _setup(monkeypatch, client=_Redis(), expected=True)
    await scheduler._exclusive(job, "daily_erp_sync")()
    assert calls == ["ran"]


def test_the_safe_set_names_real_jobs():
    sched = scheduler.get_scheduler()
    ids = {j.id for j in sched.get_jobs()}
    assert ids >= scheduler._SAFE_WITHOUT_LOCK


# ── 2.3 schema guard ─────────────────────────────────────────────────────────


class _Conn:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *_a):
        return False


def _guard(monkeypatch, state, *, production: bool, raises: bool = False):
    import app.core.preflight as preflight
    import app.database as database

    class _Engine:
        def connect(self):
            if raises:
                raise OSError("db down")
            return _Conn()

    async def fake_state(_conn):
        return state

    monkeypatch.setattr(database, "engine", lambda: _Engine())
    monkeypatch.setattr(preflight, "schema_state", fake_state)
    monkeypatch.setattr(preflight, "is_production", lambda _s, _e=None: production)
    degraded.reset()
    return SimpleNamespace()


@pytest.mark.asyncio
async def test_behind_in_production_stops_startup(monkeypatch, caplog):
    s = _guard(monkeypatch, SchemaState("behind", "078", ("079",)), production=True)
    with caplog.at_level(logging.CRITICAL), pytest.raises(SystemExit) as e:
        await schema_guard.enforce_schema_at_startup(s)
    assert e.value.code == 1
    assert "database schema is behind" in caplog.text and "alembic upgrade head" in caplog.text


@pytest.mark.asyncio
async def test_behind_outside_production_only_warns(monkeypatch, caplog):
    s = _guard(monkeypatch, SchemaState("behind", "078", ("079",)), production=False)
    with caplog.at_level(logging.WARNING):
        await schema_guard.enforce_schema_at_startup(s)
    assert "not production" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["ok", "skipped", "ahead", "unknown"])
async def test_other_states_never_stop_startup(monkeypatch, status):
    s = _guard(monkeypatch, SchemaState(status, "079", ("079",)), production=True)
    await schema_guard.enforce_schema_at_startup(s)


@pytest.mark.asyncio
async def test_unreachable_database_does_not_claim_a_stale_schema(monkeypatch):
    s = _guard(monkeypatch, SchemaState("ok", None, ()), production=True, raises=True)
    await schema_guard.enforce_schema_at_startup(s)
    assert degraded.counts() == {"schema_guard.check": 1}
