"""The reads of `test_silent_failures_postgres.py`, on a SQLite file database (runs everywhere, not in the Postgres job)."""
from __future__ import annotations

from app.core import degraded
from tests.db_helpers import gecici_veritabani
from tests.test_silent_failures_postgres import _exercise


async def test_reads_behind_the_lists_run_on_sqlite():
    degraded.reset()
    async with gecici_veritabani() as maker:
        async with maker() as session:
            await _exercise(session)
            await session.rollback()
    assert degraded.counts() == {}
    degraded.reset()
