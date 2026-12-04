"""Erasure against an analysis run in flight, on a real PostgreSQL (the CI job "Migrations on Postgres"; the step
fails if this is skipped).

A CFO run that finishes after its organisation's erasure committed must leave ZERO rows for that organisation
(`app/services/privacy/tombstone.py`):

* the checkpoint saver refuses every write once the erasure is claimed/committed: a run paused mid-graph while the
  erasure commits is resumed, and nothing of it is written;
* a results write that holds the organisation's lock in SHARED mode makes the erasure wait, and the erasure then
  deletes what it wrote; a results write after the erasure is refused;
* the run ledger writes nothing for an erased company; the agent memory insert is refused by its own condition;
* a claimed (`executing`) request is a tombstone, a `failed` one is not.

The interleavings are forced with events and a held lock, never with timing alone. Skipped unless
DATABASE_URL_OVERRIDE is a Postgres URL.
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict

import pytest
import pytest_asyncio
from langgraph.graph import END, StateGraph
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401  (registers every table)
from app.agents import checkpointer as cp
from app.config import get_settings
from app.database import Base
from app.models.erasure_record import OrgErasureRequest
from app.services import org_erasure
from app.services.privacy import ephemeral, tombstone
from app.services.privacy.tombstone import OrgErasedError, is_erased, refuse_if_erased
from tests.test_retention_postgres import put

URL = os.environ.get("DATABASE_URL_OVERRIDE", "")
T = Base.metadata.tables

pytestmark = pytest.mark.skipif(not URL.startswith("postgresql"), reason="needs the CI Postgres service")


class S(TypedDict, total=False):
    first: int
    second: int
    narrative: str


GATE: dict[str, asyncio.Event] = {}


async def step_one(state: S) -> S:
    return {"first": 1, "narrative": "Tedarikçi ZZREALNAME A.Ş. ödemesi"}  # restored text with a real name


async def step_two(state: S) -> S:
    GATE["started"].set()
    await GATE["release"].wait()  # the erasure commits while the run waits here
    return {"second": 2}


def build_app() -> Any:
    g = StateGraph(S)
    g.add_node("one", step_one)
    g.add_node("two", step_two)
    g.set_entry_point("one")
    g.add_edge("one", "two")
    g.add_edge("two", END)
    return g.compile(checkpointer=cp.get_checkpointer())


@pytest.fixture(autouse=True)
def postgres_backend(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("LANGGRAPH_CHECKPOINT", "postgres")
    monkeypatch.setattr(get_settings(), "use_sqlite", False)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    cp.reset_checkpointer()
    GATE.clear()
    yield
    pool = getattr(cp._CHECKPOINTER, "conn", None)
    if pool is not None and hasattr(pool, "close"):
        pool.close()
    cp.reset_checkpointer()


@pytest_asyncio.fixture
async def maker():
    engine = create_async_engine(URL)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def company(db: AsyncSession) -> str:
    org = await put(db, "organizations", name="Race Test", slug=f"race-{uuid.uuid4().hex[:10]}", is_active=True,
                    is_demo_guest=False)
    await db.commit()
    return org


async def checkpoint_rows(db: AsyncSession, org: str) -> int:
    total = 0
    for table in cp.CHECKPOINT_DATA_TABLES:
        total += int((await db.execute(text(f"SELECT count(*) FROM {table} WHERE thread_id LIKE :p"),
                                       {"p": cp.thread_like(org)})).scalar_one())
    return total


async def wait_for(predicate: Any, what: str, seconds: float = 20.0) -> None:
    deadline = asyncio.get_running_loop().time() + seconds
    while not await predicate():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"timed out waiting for {what}")
        await asyncio.sleep(0.05)


async def test_a_cfo_run_that_completes_after_the_erasure_commit_leaves_zero_checkpoint_rows(
    maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refusals: list[str] = []
    real = tombstone.thread_refused

    def spy(pool: Any, thread_id: str) -> bool:
        refused = real(pool, thread_id)
        if refused:
            refusals.append(thread_id)
        return refused

    monkeypatch.setattr(tombstone, "thread_refused", spy)  # before the saver is built: it binds the function
    async with maker() as db:
        org, other = await company(db), await company(db)
    GATE["started"], GATE["release"] = asyncio.Event(), asyncio.Event()
    app = build_app()
    run = asyncio.create_task(app.ainvoke({}, config=cp.checkpoint_config(str(uuid.uuid4()), org_id=org, run_id="r")))
    neighbour_cfg = cp.checkpoint_config(str(uuid.uuid4()), org_id=other, run_id="r")
    try:
        await asyncio.wait_for(GATE["started"].wait(), 30)

        async def written() -> bool:  # the input checkpoint and step one's (the library saves them asynchronously)
            async with maker() as s:
                n = await s.execute(text("SELECT count(*) FROM checkpoints WHERE thread_id LIKE :p"),
                                    {"p": cp.thread_like(org)})
                return int(n.scalar_one()) >= 2

        await wait_for(written, "step one's checkpoint")  # the run has persisted state: the erasure must find it
        async with maker() as db:
            result = await org_erasure.erase_org(db, org, storage_root=tmp_path)
        assert result.counts["_ephemeral"]["checkpoints_deleted"] > 0
        async with maker() as db:
            assert await checkpoint_rows(db, org) == 0
        GATE["release"].set()  # the run continues after the erasure committed
        outcome = await asyncio.gather(run, return_exceptions=True)
        assert refusals, f"the saver wrote for an erased organisation (run outcome: {outcome!r})"
        async with maker() as db:
            assert await checkpoint_rows(db, org) == 0, "the run wrote checkpoints after its organisation was erased"
        # another company keeps working
        GATE["started"], GATE["release"] = asyncio.Event(), asyncio.Event()
        GATE["release"].set()
        await build_app().ainvoke({}, config=neighbour_cfg)
        async with maker() as db:
            assert await checkpoint_rows(db, other) > 0
    finally:
        GATE["release"].set()
        if not run.done():
            run.cancel()
        async with maker() as db:
            await ephemeral._checkpoints_delete(db, other)
            await ephemeral._checkpoints_delete(db, org)
            await db.commit()


async def test_a_results_write_holding_the_shared_lock_makes_the_erasure_wait_then_go_with_it(
    maker, tmp_path: Path
) -> None:
    async with maker() as db:
        org = await company(db)
    async with maker() as writer, maker() as eraser:
        await refuse_if_erased(writer, org)  # the outputs' transaction of a run: lock shared, no tombstone yet
        await put(writer, "in_app_notifications", org_id=org, message="result of a run in flight")
        await put(writer, "agent_runs", org_id=org, pipeline="cfo", status="completed", attempt=1)
        erasure = asyncio.create_task(org_erasure.erase_org(eraser, org, storage_root=tmp_path))
        await asyncio.sleep(1.0)
        assert not erasure.done(), "the erasure did not wait for a results write holding the organisation's lock"
        await writer.commit()  # the run commits its results; the erasure goes on and must take them
        await asyncio.wait_for(erasure, 60)
    async with maker() as db:
        for name in ("in_app_notifications", "agent_runs"):
            t = T[name]
            n = (await db.execute(select(func.count()).select_from(t).where(t.c.org_id == org))).scalar_one()
            assert n == 0, f"{name}: a result committed while the erasure waited survived it"
    async with maker() as late:
        with pytest.raises(OrgErasedError):
            await refuse_if_erased(late, org)  # a run finishing now writes nothing


async def test_a_claimed_request_is_a_tombstone_and_a_failed_one_is_not(maker) -> None:
    async with maker() as db:
        org = await company(db)
        now = datetime.now(UTC)
        req = OrgErasureRequest(id=str(uuid.uuid4()), target_org_id=org, org_hash=tombstone.org_hash(org), mode="anonymise",
                                requested_by_hash="b" * 64, requested_at=now, expires_at=now + timedelta(days=7),
                                status="failed", scope="org")
        db.add(req)
        await db.commit()
        try:
            assert await is_erased(db, org) is False  # rolled back whole: the company keeps working
            req.status = "executing"
            await db.commit()
            assert await is_erased(db, org) is True
            with pytest.raises(OrgErasedError):
                await refuse_if_erased(db, org)
            await db.rollback()
            assert await is_erased(db, str(uuid.uuid4())) is False  # another organisation is not affected
        finally:
            await db.delete(req)
            await db.commit()


async def test_the_run_ledger_and_the_agent_memory_write_nothing_for_an_erased_organisation(
    maker, tmp_path: Path
) -> None:
    from app.agents.run_ledger import agent_run
    from app.services import agent_memory as am

    async with maker() as db:
        await db.execute(text(am._PostgreSQLBackend._CREATE))
        await db.commit()
        org, other = await company(db), await company(db)
    async with maker() as db:
        async with agent_run(db, pipeline="cfo", org_id=org, job_id=None) as handle:  # the row is committed at start
            async with maker() as eraser:
                await org_erasure.erase_org(eraser, org, storage_root=tmp_path)  # erased while the run is in flight
            handle.node("narrative")
    async with maker() as db:
        t = T["agent_runs"]
        assert (await db.execute(select(func.count()).select_from(t).where(t.c.org_id == org))).scalar_one() == 0

    backend = am._PostgreSQLBackend(URL.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        for target in (org, other):
            await backend._async_save(am.EpisodeRecord(org_id=target, agent="pnl_agent", period="2026-Q4",
                                                       summary={"k": 1}, narrative="ZZREALNAME late"))
        async with maker() as db:
            rows = dict((await db.execute(text(
                "SELECT org_id, count(*) FROM agent_memory_episodes WHERE org_id IN (:a, :b) GROUP BY org_id"),
                {"a": org, "b": other})).all())
        assert rows.get(org, 0) == 0 and rows.get(other) == 1
    finally:
        if backend._pool is not None:
            await backend._pool.close()
        async with maker() as db:
            await db.execute(text("DELETE FROM agent_memory_episodes WHERE org_id IN (:a, :b)"), {"a": org, "b": other})
            await db.commit()


# ── #164 review B1: every write path, by the session itself (privacy.write_guard) ─────────────────────────────


async def _context_rows(db: AsyncSession, org: str) -> dict[str, int]:
    out = {}
    for name in ("company_context_snapshots", "company_semantic_snapshots"):
        t = T[name]
        out[name] = int((await db.execute(select(func.count()).select_from(t).where(t.c.org_id == org))).scalar_one())
    return out


async def _redis() -> Any:
    from app.core.redis_client import get_redis

    client = await get_redis()
    assert client is not None, "the CI job has a Redis service: the Redis half of this test must run"
    return client


async def test_a_view_written_after_the_erasure_committed_and_was_swept_leaves_zero_rows(
    maker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reviewer's scenario: the continuation's unlocked check passed; while the company view was being computed
    (minutes, LLM calls) the erasure committed and its final sweep finished; THEN the view is written. Refused: no
    company context, no semantic snapshot, no Redis key, no auto-chain."""
    from app import post_completion
    from app.services import company_view
    from app.services.privacy.tombstone import sweep_erased_org

    async with maker() as db:
        org = await company(db)
    spawned: list[str] = []
    monkeypatch.setattr(post_completion, "spawn_auto_chain", lambda *a, **k: spawned.append("chain"))
    computed: list[str] = []

    def should_replace(current: Any, new: Any) -> tuple[bool, str]:
        computed.append("view")  # the view was computed for a company that was live when the check ran
        return True, "applied_by_test"

    monkeypatch.setattr(company_view, "should_replace", should_replace)
    # Deterministic order: the erasure commits and its final sweep finishes ...
    async with maker() as eraser:
        await org_erasure.erase_org(eraser, org, storage_root=tmp_path)
    async with maker() as sweeper:
        await sweep_erased_org(sweeper, org, storage_root=tmp_path)
    # ... THEN the write of the view that was computed before starts.
    chain = {"dashboard": {"period": "2026-11", "kpis": {"revenue": 1}}, "anomalies": []}
    async with maker() as db:
        applied = await post_completion.apply_company_view(str(uuid.uuid4()), org, chain, db, force=True)
    assert applied is False and computed == ["view"] and spawned == []
    async with maker() as db:
        assert await _context_rows(db, org) == {"company_context_snapshots": 0, "company_semantic_snapshots": 0}
    client = await _redis()
    assert await client.get(f"company_context:{org}") is None

    # Every writer of the context is refused, not only the continuation's explicit check (the session guard).
    from app.services.company_context import CompanyContext, save_company_context

    async with maker() as db:
        await save_company_context(CompanyContext(org_id=org), db)
    async with maker() as db:
        assert await _context_rows(db, org) == {"company_context_snapshots": 0, "company_semantic_snapshots": 0}
    assert await client.get(f"company_context:{org}") is None


async def test_a_write_that_got_past_the_guard_is_removed_by_the_next_retention_run_rows_and_redis(
    maker, tmp_path: Path
) -> None:
    from app.services.privacy import retention, write_guard

    async with maker() as db:
        org, other = await company(db), await company(db)
    async with maker() as db:
        await org_erasure.erase_org(db, org, storage_root=tmp_path)
    client = await _redis()
    async with maker() as db:
        with write_guard.exempt(db):  # a writer the guard did not see
            for target in (org, other):
                await put(db, "company_context_snapshots", org_id=target, context_json="{}")
                await put(db, "company_semantic_snapshots", org_id=target, period_key="2026-11")
            await db.commit()
    for target in (org, other):
        await client.set(f"company_context:{target}", "late", ex=600)
        await client.set(f"trend:{target}", "late", ex=600)
    try:
        async with maker() as db:
            report = await retention.run_retention(db, dry_run=True)
        assert report["counts"]["erasure_leftovers"] >= 4
        async with maker() as db:
            assert await _context_rows(db, org) == {"company_context_snapshots": 0, "company_semantic_snapshots": 0}
            assert await _context_rows(db, other) == {"company_context_snapshots": 1, "company_semantic_snapshots": 1}
        assert await client.get(f"company_context:{org}") is None and await client.get(f"trend:{org}") is None
        assert await client.get(f"company_context:{other}") is not None, "the sweep reached another company's keys"
    finally:
        await client.delete(f"company_context:{other}", f"trend:{other}")


async def test_a_long_writer_holding_the_shared_lock_through_the_session_guard_makes_the_erasure_wait(
    maker, tmp_path: Path
) -> None:
    """No explicit call: the session's own guard takes the shared lock at the first flush of the org's rows."""
    from app.models.in_app_notification import InAppNotification

    async with maker() as db:
        org = await company(db)
    async with maker() as writer, maker() as eraser:
        writer.add(InAppNotification(org_id=org, level="info", domain="cfo", message="a long run's result"))
        await writer.flush()  # write_guard: lock shared, tombstone read, then the INSERT
        erasure = asyncio.create_task(org_erasure.erase_org(eraser, org, storage_root=tmp_path))
        await asyncio.sleep(1.0)
        assert not erasure.done(), "the erasure did not wait for a writer the session guard locked"
        writer.add(InAppNotification(org_id=org, level="info", domain="cfo", message="more of it"))
        await writer.commit()
        await asyncio.wait_for(erasure, 60)
    async with maker() as db:
        t = T["in_app_notifications"]
        assert (await db.execute(select(func.count()).select_from(t).where(t.c.org_id == org))).scalar_one() == 0
        db.add(InAppNotification(org_id=org, level="info", domain="cfo", message="after"))
        with pytest.raises(OrgErasedError):
            await db.flush()


async def test_the_tombstone_costs_two_statements_per_organisation_per_transaction(maker) -> None:
    """Measured: the shared lock and the tombstone read run once per organisation per transaction, however many rows
    the transaction writes (the answer is cached on the transaction, which holds the lock)."""
    from sqlalchemy import event, update

    from app.models.in_app_notification import InAppNotification

    async with maker() as db:
        org = await company(db)
    seen: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        if "pg_advisory_xact_lock_shared" in statement:
            seen.append("lock")
        elif "org_erasure_records" in statement:
            seen.append("tombstone")

    async with maker() as db:
        engine = db.bind.sync_engine  # type: ignore[union-attr]
        event.listen(engine, "before_cursor_execute", record)
        try:
            for _ in range(2):  # two transactions, five inserts and an update each
                for i in range(5):
                    db.add(InAppNotification(org_id=org, level="info", domain="cfo", message=f"row {i}"))
                    await db.flush()
                t = T["in_app_notifications"]
                await db.execute(update(t).where(t.c.org_id == org).values(is_read=True))
                await db.commit()
        finally:
            event.remove(engine, "before_cursor_execute", record)
    assert seen == ["lock", "tombstone", "lock", "tombstone"], seen


# ── #164 review follow-ups: a rolled-back SAVEPOINT releases the lock; raw INSERTs ──────────────────────────


async def _exclusive_lock_is_free(maker: Any, org: str) -> bool:
    """Whether an erasure could take the organisation's lock exclusively right now (a probe that never waits)."""
    async with maker() as probe:
        got = bool((await probe.execute(select(func.pg_try_advisory_xact_lock(org_erasure.org_lock_key(org))))).scalar())
        await probe.rollback()
    return got


async def test_a_write_after_a_rolled_back_savepoint_takes_the_shared_lock_again(maker, tmp_path: Path) -> None:
    """PostgreSQL releases a transaction-level advisory lock taken inside a savepoint when that savepoint is rolled
    back. The guard's per-transaction cache must not say "locked" afterwards: the next guarded write of the same outer
    transaction takes the lock again, and the erasure waits for that transaction."""
    from app.models.in_app_notification import InAppNotification

    async with maker() as db:
        org = await company(db)
    async with maker() as writer, maker() as eraser:
        savepoint = await writer.begin_nested()
        writer.add(InAppNotification(org_id=org, level="info", domain="cfo", message="inside the savepoint"))
        await writer.flush()  # the guard takes the shared lock HERE, inside the savepoint
        assert not await _exclusive_lock_is_free(maker, org), "the guard did not lock at the first write"
        await savepoint.rollback()
        # The premise of the fix, observed: the lock taken inside the savepoint is gone.
        assert await _exclusive_lock_is_free(maker, org), "PostgreSQL kept the lock of a rolled-back savepoint"
        writer.add(InAppNotification(org_id=org, level="info", domain="cfo", message="after the rollback"))
        await writer.flush()  # a stale cache would skip the lock here
        assert not await _exclusive_lock_is_free(maker, org), "the write after the savepoint's rollback holds no lock"
        erasure = asyncio.create_task(org_erasure.erase_org(eraser, org, storage_root=tmp_path))
        await asyncio.sleep(1.0)
        assert not erasure.done(), "the erasure did not wait for the transaction that wrote after the rollback"
        await writer.commit()
        await asyncio.wait_for(erasure, 60)
    async with maker() as db:
        t = T["in_app_notifications"]
        assert (await db.execute(select(func.count()).select_from(t).where(t.c.org_id == org))).scalar_one() == 0
    async with maker() as late:
        late.add(InAppNotification(org_id=org, level="info", domain="cfo", message="too late"))
        with pytest.raises(OrgErasedError):
            await late.flush()


async def test_a_released_savepoint_keeps_its_lock_and_the_cache(maker) -> None:
    from app.models.in_app_notification import InAppNotification

    async with maker() as db:
        org = await company(db)
    async with maker() as writer:
        async with writer.begin_nested():
            writer.add(InAppNotification(org_id=org, level="info", domain="cfo", message="released, not rolled back"))
            await writer.flush()
        assert not await _exclusive_lock_is_free(maker, org)  # RELEASE SAVEPOINT keeps the lock
        assert org in writer.info.get("tombstone_checked", set())
        await writer.rollback()


async def test_the_raw_inserts_of_the_usage_meter_conflicts_and_temporal_events_refuse_an_erased_organisation(
    maker, tmp_path: Path
) -> None:
    """The three raw INSERTs the session guard cannot see, on the real schema (migrations 008, 014, 016): nothing is
    written for an erased company, the live one is unaffected, and the usage meter still fails soft."""
    import types

    from app.services.negotiation.consensus_engine import ConsensusEngine
    from app.services.temporal_intelligence import AnalysisEvent, TemporalIntelligenceEngine
    from app.services.usage_meter import record_usage_event

    async with maker() as db:
        erased, live = await company(db), await company(db)
    async with maker() as db:
        await org_erasure.erase_org(db, erased, storage_root=tmp_path)
    claim = types.SimpleNamespace(value=1.0, label="Nakit 100.000 TL")
    conflict = types.SimpleNamespace(agent_a="cfo", agent_b="risk", claim_a=claim, claim_b=claim)
    result = types.SimpleNamespace(agreement_score=0.5, winning_agent="cfo", narrative="karar")
    try:
        for org in (erased, live):
            async with maker() as db:
                await record_usage_event(org, "upload", db=db)  # fire-and-forget: never raises
            async with maker() as db:
                await ConsensusEngine()._persist_conflicts(org, "cash", {}, [conflict], result, db)
            async with maker() as db:
                await TemporalIntelligenceEngine(db=db)._persist_to_db(AnalysisEvent(
                    event_id=uuid.uuid4().hex, org_id=org, agent="cfo", period="2026-11", period_type="monthly",
                    metrics={"cash": 1}, narrative="özet", confidence=0.9, data_source="manual",
                    recorded_at=1_795_000_000.0))  # the column is a Unix timestamp (a datetime is refused by the driver)
        async with maker() as db:
            for table in ("usage_events", "agent_conflicts", "temporal_analysis_events"):
                rows = dict((await db.execute(text(
                    f"SELECT org_id, count(*) FROM {table} WHERE org_id IN (:a, :b) GROUP BY org_id"),
                    {"a": erased, "b": live})).all())
                assert rows.get(erased, 0) == 0, f"{table}: a raw INSERT for an erased organisation went through"
                assert rows.get(live) == 1, f"{table}: the live organisation's row was not written"
    finally:
        async with maker() as db:
            for table in ("usage_events", "agent_conflicts", "temporal_analysis_events"):
                await db.execute(text(f"DELETE FROM {table} WHERE org_id IN (:a, :b)"), {"a": erased, "b": live})
            await db.commit()


# ── tables that exist as migrations 008 / 014 made them (review of #166) ─────────────────────────────────────

MIGRATION_TABLES = ("usage_events", "temporal_analysis_events", "billing_subscriptions")


async def _seed_migration_tables(db: AsyncSession, org: str) -> None:
    await put(db, "usage_events", id=uuid.uuid4().hex, org_id=org, resource="upload")  # id is VARCHAR(32): a UUID hex
    await put(db, "temporal_analysis_events", org_id=org, event_id=str(uuid.uuid4()), agent="cfo", period="2026-11",
              metrics="{}", narrative="Tedarikçi ZZGIZLIAD A.Ş. ödemesi gecikti", recorded_at=1_795_000_000.0)
    await put(db, "billing_subscriptions", org_id=org)


async def _migration_rows(db: AsyncSession, org: str) -> dict[str, int]:
    return {t: int((await db.execute(text(f"SELECT count(*) FROM {t} WHERE org_id = :o"), {"o": org})).scalar_one())
            for t in MIGRATION_TABLES}


async def test_erasing_an_organisation_removes_its_rows_of_the_migration_only_tables_and_not_a_neighbours(
    maker, tmp_path: Path
) -> None:
    """`usage_events`, `temporal_analysis_events` (narratives, metrics) and `billing_subscriptions` had no model, so the
    erasure plan never listed them and an erased company's rows stayed. Now: gone with the erasure, the neighbour's stay,
    a late write that got past the guard is removed by the final sweep (the retention run), and the guard refuses new
    writes for an erased company."""
    from app.services.privacy import retention, write_guard

    now = datetime.now(UTC)
    async with maker() as db:
        erased, other = await company(db), await company(db)
        for org in (erased, other):
            await _seed_migration_tables(db, org)
        await db.commit()
        assert await _migration_rows(db, erased) == dict.fromkeys(MIGRATION_TABLES, 1)
    try:
        async with maker() as db:
            result = await org_erasure.erase_org(db, erased, storage_root=tmp_path)
        assert all(table in result.counts for table in MIGRATION_TABLES), sorted(result.counts)
        async with maker() as db:
            assert await _migration_rows(db, erased) == dict.fromkeys(MIGRATION_TABLES, 0)
            assert await _migration_rows(db, other) == dict.fromkeys(MIGRATION_TABLES, 1), "a neighbour's rows were touched"
            for table in MIGRATION_TABLES:  # the session guard now refuses a write for the erased company
                with pytest.raises(OrgErasedError):
                    await _seed_one(db, table, erased)
                await db.rollback()
        # a writer that raced the claim: the rows are there after the commit; the retention run's final sweep removes them
        async with maker() as db:
            with write_guard.exempt(db):
                await _seed_migration_tables(db, erased)
                await db.commit()
            assert await _migration_rows(db, erased) == dict.fromkeys(MIGRATION_TABLES, 1)
        async with maker() as db:
            await retention.run_retention(db, dry_run=True, now=now)  # dry-run on: the sweep is enforced anyway
        async with maker() as db:
            assert await _migration_rows(db, erased) == dict.fromkeys(MIGRATION_TABLES, 0), "the final sweep missed a table"
            assert await _migration_rows(db, other) == dict.fromkeys(MIGRATION_TABLES, 1)
    finally:
        async with maker() as db:
            for table in MIGRATION_TABLES:
                await db.execute(text(f"DELETE FROM {table} WHERE org_id IN (:a, :b)"), {"a": erased, "b": other})
            await db.commit()


async def _seed_one(db: AsyncSession, table: str, org: str) -> None:
    kwargs: dict[str, Any] = {"usage_events": {"id": uuid.uuid4().hex, "resource": "upload"},
                              "temporal_analysis_events": {"event_id": str(uuid.uuid4()), "agent": "cfo", "period": "2026-11",
                                                           "metrics": "{}", "recorded_at": 1_795_000_000.0},
                              "billing_subscriptions": {}}[table]
    await put(db, table, org_id=org, **kwargs)


async def test_record_analysis_writes_a_row_on_postgres_and_reads_it_back(maker) -> None:
    """`recorded_at` is a FLOAT column: the writer gave a datetime, asyncpg refused it, the error was swallowed and the
    table stayed empty. The row is really there now, with a Unix timestamp, and the engine reads it back."""
    from app.services import temporal_intelligence as ti

    ti.reset_persist_failures()
    async with maker() as db:
        org = await company(db)
    try:
        async with maker() as db:
            event = await ti.TemporalIntelligenceEngine(db=db).record_analysis_async(
                org, "cfo", {"revenue": 1500.5, "net_margin": 0.12}, period="2026-11", narrative="özet")
        assert ti.persist_failures() == {}, "the INSERT failed (see the WARNING log)"
        async with maker() as db:
            rows = (await db.execute(text(
                "SELECT event_id, agent, period, recorded_at, schema_version FROM temporal_analysis_events WHERE org_id = :o"),
                {"o": org})).all()
            assert [(r.event_id, r.agent, r.period, r.schema_version) for r in rows] == [(event.event_id, "cfo", "2026-11", 1)]
            assert isinstance(rows[0].recorded_at, float) and rows[0].recorded_at == event.recorded_at
            back = await ti.TemporalIntelligenceEngine(db=db)._read_from_db(org, "cfo", 5)
        assert [e.event_id for e in back] == [event.event_id]
        assert back[0].metrics == {"revenue": 1500.5, "net_margin": 0.12} and back[0].narrative == "özet"
        assert back[0].recorded_at == event.recorded_at
    finally:
        async with maker() as db:
            await db.execute(text("DELETE FROM temporal_analysis_events WHERE org_id = :o"), {"o": org})
            await db.commit()


async def test_every_table_of_the_migrated_schema_with_an_organisation_reference_is_in_the_erasure_inventory(maker) -> None:
    """The class of bug, on the database the migrations built: a table with an `org_id` (or `client_org_id`, ...) that the
    erasure plan, the write guard, the registry or the models do not know fails here BY NAME."""
    from sqlalchemy import inspect

    from tests.erasure_inventory import explain, missing_from_inventory

    async with maker() as db:
        conn = await db.connection()
        schema = await conn.run_sync(
            lambda sync: {t: [c["name"] for c in inspect(sync).get_columns(t)] for t in inspect(sync).get_table_names()})
    assert {"organizations", "usage_events", "temporal_analysis_events"} <= set(schema), "not a migrated database"
    missing = missing_from_inventory(schema)
    assert not missing, (
        f"tables of the migrated schema that point at an organisation and are missing from the erasure inventory: "
        f"{explain(missing)}"
    )
    # The class, not only the organisation-column case: a table linked through `job_id` or `company_id` has no model and
    # no inventory entry either. Every table of the migrated database needs a model or a reason (OUTSIDE_THE_ORM).
    from tests.erasure_inventory import without_a_model

    assert without_a_model(schema) == [], (
        "tables of the migrated database with neither an ORM model nor an OUTSIDE_THE_ORM entry (the erasure plan, the "
        f"write guard and the registry cannot see them): {without_a_model(schema)}"
    )
