"""The reads the silent-failure audit un-swallowed, on a real PostgreSQL.

Each of these used to catch every exception and answer `[]` / `0` / "no data". A statement PostgreSQL rejects (a
type mismatch, a column the migration did not create) is a ProgrammingError there, where SQLite is lenient, so on
Postgres the only proof that the query works is to run it and see no exception and no `degraded` count. Runs only
where `DATABASE_URL_OVERRIDE` is a Postgres URL over a migrated schema (the "Migrations on Postgres" CI job); the SQLite twin below runs the same
reads everywhere. Nothing is committed: every test ends in a rollback.
"""
from __future__ import annotations

import os
import uuid
from types import SimpleNamespace

import pytest
import pytest_asyncio

import app.database as database
from app.core import degraded

_ON_POSTGRES = os.environ.get("DATABASE_URL_OVERRIDE", "").startswith("postgresql")
needs_postgres = pytest.mark.skipif(not _ON_POSTGRES, reason="needs the Postgres service of the migrations job")


@pytest_asyncio.fixture
async def pg_db():
    degraded.reset()
    async with database.get_session_factory(database.engine())() as session:
        yield session
        await session.rollback()
    assert degraded.counts() == {}, f"a read was swallowed on Postgres: {degraded.counts()}"
    degraded.reset()


def _user(org_id: str):
    return SimpleNamespace(org_id=org_id, id=str(uuid.uuid4()), role="owner", email="pg@example.test")


@needs_postgres
async def test_reads_behind_the_lists_run_on_postgres(pg_db):
    await _exercise(pg_db)


@pytest.mark.skipif(_ON_POSTGRES, reason="the schema has JSONB columns; the Postgres test above covers this run")
async def test_reads_behind_the_lists_run_on_sqlite():
    from tests.db_helpers import gecici_veritabani

    degraded.reset()
    async with gecici_veritabani() as maker:
        async with maker() as session:
            await _exercise(session)
            await session.rollback()
    assert degraded.counts() == {}
    degraded.reset()


async def _exercise(db):
    from app.agents.orchestration.proactive_alerts import ProactiveAlertOrchestrator
    from app.agents.orchestration.scan_support import active_orgs
    from app.api.advanced_intelligence import get_alert_history
    from app.api.analytics import _load_cashflow_series, _load_transactions_for_job
    from app.api.compliance_extended import list_breaches, sox_status
    from app.api.negotiation import list_conflicts
    from app.api.reports_pdf import _load_dashboard_for_job
    from app.api.ws_alerts import alert_history, list_alert_rules
    from app.services.notification_service import NotificationService
    from app.services.scheduled_sync import _load_active_schedules
    from app.services.semantic.conflicts import load_open_conflicts, persist_metric_conflicts
    from app.services.semantic.rebuild import _load_canonical

    org = str(uuid.uuid4())
    user = _user(org)

    assert isinstance(await active_orgs(db), list)
    assert isinstance(await _load_active_schedules(db), list)
    assert await load_open_conflicts(org, db) == []
    assert await persist_metric_conflicts(
        org, [{"topic": "t", "agent_a": "a", "agent_b": "b", "claim_a": {}, "claim_b": {}}], db
    ) == 1
    totals, _quality = await _load_canonical(org, db)
    assert totals.count == 0
    assert await _load_transactions_for_job(str(uuid.uuid4()), db) == []
    assert await _load_cashflow_series(str(uuid.uuid4()), "revenue", db) == ([], [])
    assert await _load_dashboard_for_job(str(uuid.uuid4()), db) == {}
    assert (await alert_history(org_id=org, severity=None, days=7, acknowledged=None, user=user, db=db))["data"]["count"] == 0
    assert (await list_alert_rules(user=user, db=db))["data"]["count"] == 0
    assert (await get_alert_history(limit=20, severity=None, current_user=user, db=db))["data"]["count"] == 0
    assert (await list_conflicts(org_id=org, status="all", topic=None, user=user, db=db))["data"]["count"] >= 0
    assert await list_breaches(user=user, db=db) is not None
    assert await sox_status(user=user, db=db) is not None
    assert (await NotificationService()._load_preferences(org, db))["channels"] == ["dashboard"]
    assert await ProactiveAlertOrchestrator(db=db)._preference(org) is None
