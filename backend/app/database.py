"""
Database module — async SQLAlchemy engine and session factory.

SOLID-2 fix: replaced bare global mutable variables with threading.Lock-guarded
initialization to prevent race conditions under multi-threaded startup.

PERF-3 fix: engine is created once and cached; subsequent calls are O(1)
lock checks rather than rebuilding the engine.

Usage:
    # In FastAPI endpoints (dependency injection):
    async def my_endpoint(db: AsyncSession = Depends(get_db)):
        ...

    # In background tasks / scripts:
    from app.database import session_factory
    async with session_factory()() as db:
        ...
"""
from __future__ import annotations

import threading

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


# ── Thread-safe singleton engine ──────────────────────────────────────────────

_engine = None
_session_factory = None
_lock = threading.Lock()


_process_role = "api"


def set_process_role(role: str) -> None:
    """Mark this process as "api" (default) or "worker". Call before the engine is first used: workers get their own
    (by default no) statement and lock limits, because analyses, backfills and crons run long legitimate statements."""
    global _process_role, _engine, _session_factory
    if role not in ("api", "worker"):
        raise ValueError(f"unknown process role {role!r}")
    with _lock:
        if role != _process_role:
            _process_role = role
            _engine = None
            _session_factory = None


def postgres_server_settings(settings, role: str) -> dict[str, str]:
    """`statement_timeout` / `lock_timeout` (ms) for a Postgres connection; a limit of 0 is left out (off)."""
    if role == "worker":
        limits = {"statement_timeout": settings.worker_db_statement_timeout_ms, "lock_timeout": settings.worker_db_lock_timeout_ms}
    else:
        limits = {"statement_timeout": settings.db_statement_timeout_ms, "lock_timeout": settings.db_lock_timeout_ms}
    return {name: str(ms) for name, ms in limits.items() if ms > 0}


def _build_engine():
    settings = get_settings()
    if settings.database_url.startswith("sqlite"):
        kwargs: dict = {
            "echo": False,
            "connect_args": {
                "check_same_thread": False,
                # SQLite defaults busy_timeout to 0: a second writer fails
                # instantly with "database is locked" rather than waiting. Two
                # concurrent requests in dev were enough to hit it. Postgres
                # (prod) has no equivalent problem.
                "timeout": settings.sqlite_busy_timeout_sec,
            },
        }
    else:
        kwargs = {
            "echo": False,
            "pool_pre_ping": True,
            # Capacity math lives in config: workers × pool must stay under
            # Postgres max_connections — a silent default of 30 per process
            # crossed it with four processes.
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
            "pool_recycle": 1800,
        }
        server_settings = postgres_server_settings(settings, _process_role)
        if server_settings:
            kwargs["connect_args"] = {"server_settings": server_settings}
    return create_async_engine(settings.database_url, **kwargs)


def engine():
    """Return the singleton async engine. Thread-safe initialization."""
    global _engine
    if _engine is None:
        with _lock:
            # Double-checked locking pattern
            if _engine is None:
                _engine = _build_engine()
    return _engine


def session_factory():
    """Return the singleton async_sessionmaker. Thread-safe initialization."""
    global _session_factory
    if _session_factory is None:
        # Built before taking the lock: engine() takes the same lock, which is
        # not reentrant. Holding it here deadlocked the event loop on the first
        # request whenever nothing had built the engine yet (Postgres, where
        # the lifespan skips create_all).
        eng = engine()
        with _lock:
            if _session_factory is None:
                _session_factory = async_sessionmaker(
                    eng,
                    expire_on_commit=False,
                    class_=AsyncSession,
                )
    return _session_factory


# ── Public helpers ────────────────────────────────────────────────────────────

def get_engine():
    """Alias for engine() — kept for backward compatibility."""
    return engine()


def get_session_factory(eng=None):
    """
    Return session factory for a given engine.

    If eng is None, uses the singleton engine.
    Useful in tests where you want to inject a test engine.
    """
    if eng is None:
        return session_factory()
    return async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncSession:  # type: ignore[misc]
    """FastAPI dependency — yields an async session, auto-closed on exit."""
    async with session_factory()() as session:
        yield session
