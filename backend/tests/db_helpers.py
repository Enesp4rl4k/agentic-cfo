"""A throwaway database per test, with a real connection per session.

Tests used `sqlite+aiosqlite:///:memory:`, which SQLAlchemy serves with
StaticPool: every session on the engine shares ONE sqlite connection, so the
sessions are not isolated from each other. A session's uncommitted writes are
visible to the others, and any session that closes with a transaction open
(a test polling a row, a request's `get_db`) issues ROLLBACK on that shared
connection — discarding another session's INSERT/UPDATE that has run but not
yet committed. Its `commit()` then succeeds with nothing to commit. Code that
writes from a background task (the review continuation, the worker,
`app.core.background.spawn`) while a test or a request reads through another
session lost writes this way, at random, depending on how the event loop
interleaved the two: the "flaky" approval, category-rule and company-view
tests.

A file gets a normal pool: one connection per session, real transaction
isolation, and SQLite's own locking serialises writers, as Postgres would.
"""
from __future__ import annotations

import atexit
import os
import shutil
import tempfile
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

_DIR = tempfile.mkdtemp(prefix="aicfo_test_db_")
atexit.register(shutil.rmtree, _DIR, ignore_errors=True)


def gecici_motor(*, template: str | None = None, **kwargs: Any) -> AsyncEngine:
    """An engine on a fresh SQLite file, deleted when the engine is disposed.

    `template`: a finished database file to start from (a byte copy: the test still gets a file of its own).
    """
    path = os.path.join(_DIR, f"{uuid.uuid4().hex}.db")
    if template is not None:
        shutil.copyfile(template, path)
    kwargs.setdefault("connect_args", {}).setdefault("timeout", 30)
    engine = create_async_engine(f"sqlite+aiosqlite:///{path}", **kwargs)

    @event.listens_for(engine.sync_engine, "connect")
    def _pragmas(dbapi_conn: Any, _record: Any) -> None:
        cur = dbapi_conn.cursor()
        # WAL: readers and the writer do not block each other, closer to
        # Postgres than rollback-journal locking. Durability is not the point
        # of a throwaway file, so no fsync.
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=OFF")
        cur.close()

    @event.listens_for(engine.sync_engine, "engine_disposed")
    def _sil(_engine: Any) -> None:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(path + suffix)
            except OSError:
                pass

    return engine


_SCHEMA_TEMPLATES: dict[tuple, str] = {}


def _schema_template() -> str:
    """A file holding the app's full schema, built once per process and copied for every test.

    `create_all` over every table cost about as much as the rest of a small test; a copy of the finished file is the
    same empty schema, and each test still opens its own copy (nothing is shared, and a test that writes never
    touches the template). Keyed on the tables and their columns, so a model added or changed after the first call
    (a test's own table on `Base`) gets a template of its own.
    """
    from sqlalchemy import create_engine

    from app.database import Base

    key = tuple((t.name, tuple(c.name for c in t.columns)) for t in Base.metadata.sorted_tables)
    path = _SCHEMA_TEMPLATES.get(key)
    if path is None:
        path = os.path.join(_DIR, f"schema-template-{len(_SCHEMA_TEMPLATES)}.db")
        engine = create_engine(f"sqlite:///{path}")
        try:
            Base.metadata.create_all(engine)
        finally:
            engine.dispose()
        _SCHEMA_TEMPLATES[key] = path
    return path


@asynccontextmanager
async def gecici_veritabani(tables: Sequence[Any] | None = None) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """The app's schema (or just `tables`) on a fresh file; yields its sessionmaker."""
    from app.database import Base

    if tables is not None:  # every write consults the erasure tombstone (app/services/privacy/write_guard.py)
        from app.models.erasure_record import OrgErasureRecord, OrgErasureRequest

        tables = [*tables, *(t.__table__ for t in (OrgErasureRecord, OrgErasureRequest) if t.__table__ not in tables)]
    if tables is None:
        engine = gecici_motor(template=_schema_template())
    else:
        engine = gecici_motor()
    try:
        if tables is not None:
            async with engine.begin() as conn:
                await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@asynccontextmanager
async def gecici_oturum() -> AsyncIterator[AsyncSession]:
    """One session on a fresh schema, for tests that need nothing more."""
    async with gecici_veritabani() as maker, maker() as session:
        yield session
