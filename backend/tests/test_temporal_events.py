"""The temporal analysis log (`temporal_analysis_events`, migration 008) actually gets written.

Two defects hid each other (review of #166): `recorded_at` was a `datetime` for a FLOAT (Unix timestamp) column, which
asyncpg refuses (SQLite accepts anything, so no SQLite test could see it), and the two endpoints that record an event
`await`ed the synchronous `record_analysis`, which returns the event and writes nothing (a TypeError, a 500). The write
failure itself was swallowed at debug level. The PostgreSQL twin is `test_temporal_events_postgres.py` (CI).
"""
from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.core import clock
from app.models.temporal_event import TemporalAnalysisEvent
from app.services import temporal_intelligence as ti
from tests.api_helpers import kullanici
from tests.db_helpers import gecici_veritabani

NARRATIVE = "Tedarikçi ZZGIZLIAD A.Ş. ödemesi gecikti"


@pytest.fixture(autouse=True)
def _clean_counter():
    ti.reset_persist_failures()
    yield
    ti.reset_persist_failures()


def test_the_instant_of_an_event_is_a_unix_float_from_the_clock_seam() -> None:
    event = ti.AnalysisEvent.create("o", "cfo", "2026-11", {"a": 1})
    assert isinstance(event.recorded_at, float)
    assert abs(event.recorded_at - clock.TEST_INSTANT.timestamp()) < 3600  # the pinned test clock, not the wall clock
    with clock.pinned(datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC), tick=False):
        assert ti.AnalysisEvent.create("o", "cfo", "2030-01", {}).recorded_at == datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC).timestamp()
    assert isinstance(event.to_dict()["recorded_at"], float)  # JSON / Redis score safe


def test_a_datetime_given_by_a_caller_becomes_a_unix_timestamp() -> None:
    at = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)
    event = ti.AnalysisEvent(event_id="e", org_id="o", agent="cfo", period="2026-11", period_type="monthly", metrics={},
                             narrative="", confidence=0.5, data_source="manual", recorded_at=at)
    assert event.recorded_at == at.timestamp() and isinstance(event.recorded_at, float)


async def test_a_recorded_analysis_is_written_and_read_back() -> None:
    org = str(uuid.uuid4())
    async with gecici_veritabani() as maker:
        async with maker() as db:
            engine = ti.TemporalIntelligenceEngine(db=db)
            event = await engine.record_analysis_async(org, "cfo", {"revenue": 1500.5}, period="2026-11", narrative=NARRATIVE)
        async with maker() as db:
            row = (await db.execute(select(TemporalAnalysisEvent).where(TemporalAnalysisEvent.org_id == org))).scalar_one()
            assert isinstance(row.recorded_at, float) and row.recorded_at == event.recorded_at
            back = await ti.TemporalIntelligenceEngine(db=db)._read_from_db(org, "cfo", 5)
    assert [e.event_id for e in back] == [event.event_id]
    assert back[0].metrics == {"revenue": 1500.5} and back[0].narrative == NARRATIVE and back[0].recorded_at == event.recorded_at
    assert ti.persist_failures() == {}


async def test_a_failed_write_is_visible_by_type_never_by_content(caplog: pytest.LogCaptureFixture) -> None:
    org = str(uuid.uuid4())
    async with gecici_veritabani(tables=[]) as maker:  # no temporal table: the INSERT fails
        async with maker() as db:
            with caplog.at_level(logging.WARNING, logger=ti.logger.name):
                event = await ti.TemporalIntelligenceEngine(db=db).record_analysis_async(
                    org, "cfo", {"revenue": 1}, period="2026-11", narrative=NARRATIVE)
    assert event.event_id  # non-fatal for the caller
    records = [r for r in caplog.records if r.levelno >= logging.WARNING and "temporal_analysis_events" in r.getMessage()]
    assert len(records) == 1 and "OperationalError" in records[0].getMessage()
    assert "ZZGIZLIAD" not in caplog.text and org not in caplog.text, "the log names the exception type only"
    assert ti.persist_failures() == {"OperationalError": 1}


async def test_the_record_endpoints_write_the_event(client) -> None:
    """They `await`ed the synchronous method (TypeError -> 500) and so never wrote anything."""
    headers, org, _ = await kullanici(client, "temporal@example.com")
    body = {"agent": "cfo", "period": "2026-11", "metrics": {"revenue": 10}, "narrative": NARRATIVE}
    r = await client.post("/api/v1/temporal/record", json=body, headers=headers)
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["data"]["recorded_at"], float)
    async with client._maker() as db:
        rows = (await db.execute(select(TemporalAnalysisEvent).where(TemporalAnalysisEvent.org_id == org))).scalars().all()
    assert [x.narrative for x in rows] == [NARRATIVE]


@pytest.mark.parametrize("path", ["/api/v1/temporal/history/cfo", "/api/v1/temporal/health-timeline"])
async def test_the_history_endpoints_cap_limit_and_refuse_beyond_it(client, path: str) -> None:
    """`limit` was unbounded: one request could ask for every narrative the company ever stored."""
    from app.api.intelligence import MAX_HISTORY_LIMIT

    headers, _, _ = await kullanici(client, f"temporal-limit-{abs(hash(path))}@example.com")
    assert MAX_HISTORY_LIMIT == 100
    for ok in (1, 12, MAX_HISTORY_LIMIT):
        r = await client.get(path, params={"limit": ok}, headers=headers)
        assert r.status_code == 200, (ok, r.text)
    for bad in (MAX_HISTORY_LIMIT + 1, 100_000, 0, -1):
        r = await client.get(path, params={"limit": bad}, headers=headers)
        assert r.status_code == 422, (bad, r.status_code)
    assert (await client.get(path, headers=headers)).status_code == 200  # the default stays
