"""Settings for the Host allow-list and the Postgres statement/lock limits (split out of `config.py`, which is at the
module-length ceiling). `Settings` composes this class; every field is read from the environment through it."""
from __future__ import annotations

from pydantic import BaseModel, Field


class HostAndDatabaseLimitSettings(BaseModel):
    # Postgres connection pool, per process. Capacity math for operators:
    #   (uvicorn workers + ARQ workers) × (pool_size + max_overflow + 5)
    #   must stay below Postgres max_connections (default 100). The + 5 is the
    #   LangGraph checkpoint pool (`checkpointer._postgres_saver`, max_size=5),
    #   opened by every process that builds the saver (API, both workers).
    # With the shipped defaults (2+2 processes × 35) that is 140 — under the
    # production compose's max_connections=200; raise max_connections or lower
    # these before raising process counts.
    db_pool_size: int = 20
    db_max_overflow: int = 10
    # Postgres per-statement and lock-wait limits, in milliseconds (0 = off). Applied to the API
    # process's connections as server settings; SQLite ignores them. The ARQ workers and the scheduler
    # (analysis, maintenance, crons: long legitimate statements) have their own pair, off by default.
    # Alembic, pg_dump/restore and the LangGraph saver use their own connections and are never limited.
    db_statement_timeout_ms: int = Field(30_000, ge=0)
    db_lock_timeout_ms: int = Field(5_000, ge=0)
    worker_db_statement_timeout_ms: int = Field(0, ge=0)
    worker_db_lock_timeout_ms: int = Field(0, ge=0)

    # Host headers the API answers to, comma-separated (TrustedHostMiddleware). Empty = no check
    # (development, tests). Production (APP_ENV=production|staging) refuses to start with it empty.
    allowed_hosts: str = ""

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]


class LoginGuardSettings(BaseModel):
    """Failed sign-in counter, temporary lockout and alerts (`services/login_guard.py`)."""

    login_guard_enabled: bool = True
    # Consecutive failures for one account inside the window that lock it; the lock then lasts `login_lock_minutes`.
    login_lock_threshold: int = Field(10, ge=1)
    login_failure_window_minutes: int = Field(15, ge=1)
    login_lock_minutes: int = Field(15, ge=1)
    # Failures across the whole system inside the window that tell the operators (once per window).
    login_failure_alert_threshold: int = Field(50, ge=1)
