"""Prova 9, bulgu 7: yerel SQLite dosyası tek bir bitmeyen okuma yüzünden kilitlenmez.

Eski davranış (rollback günlüğü): bir bağlantı okuma işlemini hiç bitirmezse, yazmak isteyen ikinci bağlantı commit'te bekler ve
PENDING kilidini alır; ondan sonra her yeni bağlantı (okuyanlar dahil, dışarıdan açılan düz `sqlite3` bile) "database is
locked" der ve süreç yeniden başlatılana kadar düzelmez. Motor artık dosya veritabanını WAL kipinde açar.
"""
from __future__ import annotations

import sqlite3

import pytest

import app.database as database
from app.config import get_settings


@pytest.fixture
def file_engine(tmp_path, monkeypatch):
    url = f"sqlite+aiosqlite:///{(tmp_path / 'pilot.db').as_posix()}"
    monkeypatch.setattr(get_settings(), "database_url_override", url)
    monkeypatch.setattr(database, "_engine", None)
    monkeypatch.setattr(database, "_session_factory", None)
    yield tmp_path / "pilot.db"
    monkeypatch.setattr(database, "_engine", None)
    monkeypatch.setattr(database, "_session_factory", None)


def _wedge(path, mode: str) -> tuple[str, str]:
    """A reader that never ends, a writer that commits, then a brand-new connection: what each one is told."""
    setup = sqlite3.connect(path)
    setup.execute(f"PRAGMA journal_mode={mode}")
    setup.execute("create table if not exists t(a)")
    setup.execute("insert into t values (1)")
    setup.commit()
    setup.close()
    reader = sqlite3.connect(path, timeout=0.5, isolation_level=None)
    reader.execute("begin")
    reader.execute("select * from t").fetchone()
    writer = sqlite3.connect(path, timeout=0.5, isolation_level=None)
    writer.execute("begin immediate")
    writer.execute("insert into t values (2)")
    try:
        writer.execute("commit")
        committed = "ok"
    except sqlite3.OperationalError as exc:
        committed = str(exc)
    try:
        seen = str(sqlite3.connect(path, timeout=0.5).execute("select count(*) from t").fetchone()[0])
    except sqlite3.OperationalError as exc:
        seen = str(exc)
    for c in (reader, writer):
        c.close()
    return committed, seen


def test_the_old_mode_is_what_wedged_the_file_and_wal_is_not(tmp_path):
    assert _wedge(tmp_path / "old.db", "delete") == ("database is locked", "database is locked")
    assert _wedge(tmp_path / "new.db", "wal") == ("ok", "2")


async def test_the_engine_opens_a_file_database_in_wal_mode_and_keeps_the_busy_timeout(file_engine):
    from sqlalchemy import text

    engine = database.engine()
    async with engine.connect() as conn:
        assert (await conn.execute(text("PRAGMA journal_mode"))).scalar() == "wal"
        assert (await conn.execute(text("PRAGMA busy_timeout"))).scalar() == int(get_settings().sqlite_busy_timeout_sec * 1000)
    await engine.dispose()


async def test_a_session_left_open_does_not_stop_another_from_writing_or_a_third_from_reading(file_engine):
    from sqlalchemy import text

    engine = database.engine()
    async with engine.begin() as conn:
        await conn.execute(text("create table t(a integer)"))
        await conn.execute(text("insert into t values (1)"))
    leaked = await engine.connect()                    # a reader that never ends its transaction
    await leaked.execute(text("select * from t"))
    async with engine.begin() as writer:               # commits while the reader is still open
        await writer.execute(text("insert into t values (2)"))
    async with engine.connect() as fresh:
        assert (await fresh.execute(text("select count(*) from t"))).scalar() == 2
    outside = sqlite3.connect(file_engine, timeout=0.5)   # and so can a plain connection from outside the process
    assert outside.execute("select count(*) from t").fetchone()[0] == 2
    outside.close()
    await leaked.close()
    await engine.dispose()
