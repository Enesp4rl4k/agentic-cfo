"""Operations endpoints: what is running (`/version`) and whether it can serve (`/ready`).

`/health` (liveness) says the process answers. `/ready` says it is fit to take traffic and whether the
machinery around it works. Two kinds of check, because they call for different reactions:

* required (database, schema at the code's head, Redis in production): a failure answers 503, so a
  proxy or `docker compose` stops sending requests to an API that would fail them.
* advisory (worker alive, scheduler/outbox pass recent, outbox backlog, failed mail): a failure answers
  200 with `status: degraded`. Taking the API out of rotation because the worker is down would turn a
  background fault into an outage; monitoring alerts on `degraded` instead.

Neither endpoint returns an exception text or a host name. `/version` is the same for everyone. `/ready` is
unauthenticated, so an anonymous caller gets only the overall status and `ok | degraded | fail | skipped`
per check; the migration revision, outbox counts, worker state and the last backup report go to platform
operators only (their bearer token; no extra shared secret to rotate).
"""

from __future__ import annotations

import asyncio
import hmac
import os
import time
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import is_platform_operator
from app.api.auth import _bearer, get_current_user
from app.config import get_settings
from app.core import degraded, heartbeat
from app.core.preflight import app_env, code_heads, is_production, schema_state
from app.core.redis_client import redis_enabled
from app.database import get_db
from app.models.outbox_message import FAILED, PENDING, OutboxMessage
from app.services.ops_watch import backup_state, record_backup_report

router = APIRouter()

CHECK_TIMEOUT_SECONDS = 3.0
# An outbox pass runs every five minutes; two missed passes is a stalled sender.
OUTBOX_PASS_MAX_AGE_SECONDS = 600
# A pending message older than this was due at the sender's last pass at the latest.
OUTBOX_PENDING_MAX_AGE = timedelta(minutes=15)
OUTBOX_FAILED_WINDOW = timedelta(hours=24)
_SCHEMA_TTL_SECONDS = 30.0

_schema_cache: tuple[float, dict[str, Any]] | None = None


def _reset_cache() -> None:
    global _schema_cache
    _schema_cache = None


def _check(ok: bool | None, *, required: bool, code: str, **extra: Any) -> dict[str, Any]:
    return {"ok": ok, "required": required, "code": code, **extra}


async def _bounded(awaitable: Awaitable[dict[str, Any]], *, required: bool, name: str) -> dict[str, Any]:
    try:
        return await asyncio.wait_for(awaitable, CHECK_TIMEOUT_SECONDS)
    except TimeoutError:
        return _check(False, required=required, code=f"{name}_timeout")
    except Exception:
        return _check(False, required=required, code=f"{name}_error")


async def _database(db: AsyncSession) -> dict[str, Any]:
    await db.execute(select(literal(1)))
    return _check(True, required=True, code="ok")


async def _migrations(db: AsyncSession) -> dict[str, Any]:
    global _schema_cache
    now = time.monotonic()
    if _schema_cache is not None and now - _schema_cache[0] < _SCHEMA_TTL_SECONDS:
        return _schema_cache[1]
    state = await schema_state(await db.connection())
    if state.status == "skipped":
        result = _check(True, required=True, code="skipped_sqlite")
    else:
        result = _check(
            state.at_head, required=True, code=state.status, current=state.current, head=list(state.heads)
        )
    _schema_cache = (now, result)
    return result


def _redis_client() -> Any:
    import redis.asyncio as aioredis

    return aioredis.from_url(
        get_settings().redis_url,
        decode_responses=True,
        socket_connect_timeout=CHECK_TIMEOUT_SECONDS - 1,
        socket_timeout=CHECK_TIMEOUT_SECONDS - 1,
    )


async def _broker_checks(production: bool) -> dict[str, dict[str, Any]]:
    """Redis ping, the two ARQ workers' health keys, and the outbox pass heartbeat, on one connection."""
    if not redis_enabled():
        off = _check(None, required=False, code="redis_disabled")
        return {"redis": off, "worker": off, "scheduler": off}
    client = _redis_client()
    try:
        try:
            await client.ping()
        except Exception:
            down = _check(False, required=True, code="unreachable")
            skipped = _check(None, required=False, code="redis_unreachable")
            return {"redis": down, "worker": skipped, "scheduler": skipped}
        from arq.constants import health_check_key_suffix

        settings = get_settings()
        keys = (settings.arq_analysis_queue_name, settings.arq_maintenance_queue_name)
        alive = [bool(await client.exists(f"{queue}{health_check_key_suffix}")) for queue in keys]
        age = await heartbeat.age_seconds(client, "outbox_pass")
        fresh = age is not None and age <= OUTBOX_PASS_MAX_AGE_SECONDS
        return {
            "redis": _check(True, required=production, code="ok"),
            "worker": _check(
                all(alive), required=False, code="ok" if all(alive) else "worker_not_seen",
                analysis=alive[0], maintenance=alive[1],
            ),
            "scheduler": _check(
                fresh, required=False, code="ok" if fresh else "no_recent_outbox_pass",
                last_pass_seconds_ago=None if age is None else int(age),
            ),
        }
    finally:
        await client.aclose()


async def _checkpointer(production: bool) -> dict[str, Any]:
    """Whether agent runs can be resumed in another process: the saver is durable (Postgres or SQLite), not the
    per-process memory fallback. Memory chosen on purpose (LANGGRAPH_CHECKPOINT=memory) is skipped, not failed."""
    from app.agents.checkpointer import checkpointer_status

    status = await asyncio.to_thread(checkpointer_status)
    if status["durable"] is None:
        return _check(None, required=False, code="memory_by_choice", backend=status["backend"])
    ok = bool(status["durable"])
    return _check(ok, required=production, code="durable" if ok else "memory_fallback", backend=status["backend"])


async def _outbox(db: AsyncSession) -> dict[str, Any]:
    now = datetime.now(UTC)
    # A row never tried is due from its not-before time (alert quiet hours), not from when it was written.
    due_since = case(
        (OutboxMessage.attempts == 0, func.coalesce(OutboxMessage.next_attempt_at, OutboxMessage.created_at)),
        else_=OutboxMessage.created_at,
    )
    stuck = (
        await db.execute(
            select(func.count()).select_from(OutboxMessage).where(
                OutboxMessage.status == PENDING, due_since < now - OUTBOX_PENDING_MAX_AGE
            )
        )
    ).scalar_one()
    failed = (
        await db.execute(
            select(func.count()).select_from(OutboxMessage).where(
                OutboxMessage.status == FAILED, OutboxMessage.created_at > now - OUTBOX_FAILED_WINDOW
            )
        )
    ).scalar_one()
    ok = stuck == 0 and failed == 0
    return _check(ok, required=False, code="ok" if ok else "backlog_or_failures", pending_overdue=stuck, failed_24h=failed)


def summarise(checks: dict[str, dict[str, Any]]) -> tuple[str, int]:
    """(`ready` | `degraded` | `not_ready`, HTTP status). Only a failed required check is a 503."""
    if any(c["ok"] is False and c["required"] for c in checks.values()):
        return "not_ready", 503
    if any(c["ok"] is False for c in checks.values()):
        return "degraded", 200
    return "ready", 200


def _verdict(check: dict[str, Any]) -> str:
    """The only thing an anonymous caller learns about one check: ok | degraded | fail | skipped."""
    if check["ok"] is None:
        return "skipped"
    if check["ok"]:
        return "ok"
    return "fail" if check["required"] else "degraded"


async def _caller_is_operator(request: Request, credentials: HTTPAuthorizationCredentials | None, db: AsyncSession) -> bool:
    """Whether the request carries a valid session of a platform operator. Any failure means "no": the
    probe must never answer differently (or fail) because of a bad or missing credential."""
    if credentials is None:
        return False
    try:
        user = await get_current_user(request, credentials, None, db)
    except Exception:
        return False
    return is_platform_operator(user.email, get_settings().platform_operator_emails)


async def _llm_egress_state(db: AsyncSession) -> dict[str, Any]:
    """For operators: AI calls refused in masked mode since this process started (fail closed), and how many
    stored embeddings await re-indexing under their company's current data mode / pseudonym key."""
    from app.platform.llm_egress import refusals
    from app.services.rag_reindex import pending_total

    try:
        pending = await pending_total(db)
    except Exception:
        pending = None
    return {"refused_since_start": refusals.counts(), "embeddings_awaiting_reindex": pending}


async def _retention_state(db: AsyncSession) -> dict[str, Any]:
    """For operators: whether retention deletes or only counts, which purges delete anyway, and the last run's report
    (counts per store, no content). RETENTION_DRY_RUN=true in production is also a preflight warning."""
    from app.models.privacy_records import RetentionRun
    from app.services.privacy.retention import ENFORCED_ALWAYS, action

    dry = bool(get_settings().retention_dry_run)
    last = (await db.execute(select(RetentionRun).order_by(RetentionRun.started_at.desc()).limit(1))).scalar_one_or_none()
    report = None
    if last is not None:
        counts = dict(last.counts or {})
        report = {"started_at": last.started_at.isoformat() if last.started_at else None, "status": last.status,
                  "dry_run": last.dry_run, "counts": counts,
                  "actions": {k: action(k, bool(last.dry_run)) for k in counts}}
    return {"dry_run": dry, "enforced_always": sorted(ENFORCED_ALWAYS), "last_run": report,
            "action_needed": ("RETENTION_DRY_RUN=true: review the last report, then set it to false "
                              "(docs/ops/first-deploy-checklist.md)") if dry else None}


@router.get("/ready")
async def ready(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)] = None,
) -> JSONResponse:
    """Readiness. Anonymous (the uptime monitor, a proxy health check): `status` and, per check, only
    `ok | degraded | fail | skipped`; the HTTP status carries the same (503 = not ready). Revision, outbox
    counts, worker state and backup times are for platform operators (a bearer token of one)."""
    production = is_production(get_settings())
    checks: dict[str, dict[str, Any]] = {
        "database": await _bounded(_database(db), required=True, name="database"),
    }
    if checks["database"]["ok"]:
        checks["migrations"] = await _bounded(_migrations(db), required=True, name="migrations")
        checks["outbox"] = await _bounded(_outbox(db), required=False, name="outbox")
    else:
        checks["migrations"] = _check(None, required=True, code="database_down")
        checks["outbox"] = _check(None, required=False, code="database_down")
    checks["checkpointer"] = await _bounded(_checkpointer(production), required=production, name="checkpointer")
    try:
        checks.update(await asyncio.wait_for(_broker_checks(production), CHECK_TIMEOUT_SECONDS + 1))
    except Exception:
        checks["redis"] = _check(False, required=production, code="redis_error")
    status, http = summarise(checks)
    if await _caller_is_operator(request, credentials, db):
        data: dict[str, Any] = {"status": status, "checks": checks, "detail": True}
        if checks["database"]["ok"]:
            try:
                data["backup"] = await backup_state(db)
            except Exception:
                data["backup"] = {"error": "unreadable"}
            data["llm_egress"] = await _llm_egress_state(db)
            data["degraded_since_start"] = degraded.counts()  # swallowed failures per site (app/core/degraded.py)
            try:
                data["retention"] = await _retention_state(db)
            except Exception:
                data["retention"] = {"error": "unreadable"}
    else:
        data = {"status": status, "checks": {name: _verdict(c) for name, c in checks.items()}}
    return JSONResponse(status_code=http, content={"data": data, "error": None})


@router.get("/version")
async def version() -> dict[str, Any]:
    """What is running: the commit the image was built from, and the migration head it expects.

    The commit comes from GIT_SHA (a build arg in backend/Dockerfile) or, on the compose stack, from
    IMAGE_TAG. "unknown" says a build that was not told, never a guess."""
    commit = os.environ.get("GIT_SHA") or os.environ.get("IMAGE_TAG") or "unknown"
    return {
        "data": {
            "commit": commit,
            "built_at": os.environ.get("BUILD_TIME") or None,
            "schema_head": list(code_heads()),
            "environment": app_env() or ("production" if is_production(get_settings()) else "development"),
        },
        "error": None,
    }


class BackupReport(BaseModel):
    """What the backup cron says when it ends: `ok` true or false, and a short word of detail."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    detail: str = Field(default="", max_length=200)


@router.post("/platform/ops/backup-report")
async def backup_report(
    body: BackupReport,
    db: Annotated[AsyncSession, Depends(get_db)],
    x_ops_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """The backup cron reports success or failure (`scripts/report-backup.sh`).

    Protected by a shared secret in `X-Ops-Token` (`OPS_REPORT_TOKEN`), because a cron has no user account.
    Unset secret: 404, as if the route did not exist. Stores the time of the last success for the operator
    view of `/ready`; a failure alerts the operators at once, and a success report that stops coming alerts
    them after `BACKUP_MAX_AGE_HOURS` (services/ops_watch.py). Keeps no path, size or host."""
    expected = get_settings().ops_report_token
    if not expected:
        raise HTTPException(status_code=404, detail="Not Found")
    if not x_ops_token or not hmac.compare_digest(x_ops_token.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Geçersiz operasyon anahtarı.")
    state = await record_backup_report(db, ok=body.ok, detail=body.detail)
    await db.commit()
    return {"data": {"recorded": True, "last_success_at": state.get("last_success_at")}, "error": None}
