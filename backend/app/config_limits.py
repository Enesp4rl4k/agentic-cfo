"""Settings for the Host allow-list and the Postgres statement/lock limits (split out of `config.py`, which is at the
module-length ceiling). `Settings` composes this class; every field is read from the environment through it."""
from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from pydantic import BaseModel, Field, model_validator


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


class UploadLimitSettings(BaseModel):
    """Pre-parse limits for an uploaded file (app/services/ingest/upload_limits.py). They refuse the file at the door,
    with a 4xx and nothing stored; the parser children keep their own, tighter `sheet_*` / `pdf_*` limits as a second line."""
    # ZIP-based files (.xlsx, .xlsm, .docx, .zip), judged from the central directory without extracting.
    upload_zip_max_uncompressed_mb: int = Field(200, ge=1)    # all members together
    upload_zip_max_member_mb: int = Field(100, ge=1)          # any single member
    upload_zip_max_ratio: int = Field(100, ge=1)              # uncompressed : compressed, for members above `upload_zip_ratio_min_mb`
    upload_zip_ratio_min_mb: int = Field(1, ge=1)
    upload_zip_max_members: int = Field(2000, ge=1)
    # Pages of a PDF (counted in a parser child, never in the API process) and rows of a CSV / each .xlsx sheet.
    upload_max_pdf_pages: int = Field(200, ge=1)
    upload_max_rows: int = Field(200_000, ge=1)


class LoginGuardSettings(BaseModel):
    """Failed sign-in counter, temporary lockout and alerts (`services/login_guard.py`)."""

    login_guard_enabled: bool = True
    # Consecutive failures for one account inside the window that lock it; the lock then lasts `login_lock_minutes`.
    login_lock_threshold: int = Field(10, ge=1)
    login_failure_window_minutes: int = Field(15, ge=1)
    login_lock_minutes: int = Field(15, ge=1)
    # Failures across the whole system inside the window that tell the operators (once per window).
    login_failure_alert_threshold: int = Field(50, ge=1)


class DataStoreAccessSettings(BaseModel):
    """How strictly production insists on a least-privilege Postgres role and a Redis password (docs/ops/runbook.md,
    §7). Off by default so the Helm/k8s manifests, which have no such roles yet, keep starting;
    `docker-compose.prod.yml` turns both on."""

    # True: the preflight (`--db`) refuses a role that is a superuser or can create databases/roles, or can CREATE in the
    # `public` schema. False: the same finding is only a WARN. The compose `migrate` job sets False: it IS the owner.
    db_require_least_privilege: bool = False
    # True: production refuses a REDIS_URL without a password. False: a WARN.
    redis_require_password: bool = False

    # Redis password, kept apart from REDIS_URL so a compose file never has to spell `redis://:<password>@host`. When set
    # and REDIS_URL carries none, the settings put it into `redis_url`, which every Redis client in the app reads.
    redis_password: str = ""

    @model_validator(mode="after")
    def _redis_password_into_url(self) -> Any:
        url: str = getattr(self, "redis_url", "")
        if not self.redis_password or not url:
            return self
        parts = urlsplit(url)
        if parts.password or not parts.hostname:
            return self
        host = parts.hostname + (f":{parts.port}" if parts.port else "")
        netloc = f":{quote(self.redis_password, safe='')}@{host}"
        object.__setattr__(self, "redis_url", urlunsplit(parts._replace(netloc=netloc)))
        return self
