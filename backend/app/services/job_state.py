"""Atomic job state transitions — the claim is the idempotency mechanism.

Design (DDIA Ch.7 "Concurrency", Ch.11 "idempotent operations"):
  - The *database* is the single source of truth for who runs a job. A
    check-then-enqueue in the API cannot stop a double-click: both requests
    pass the read before either writes. So duplicates are allowed to be
    enqueued, and the **worker claim** — one atomic
    `UPDATE ... SET status='analyzing' WHERE status IN ('pending','failed')`
    whose rowcount decides — runs exactly once. The second delivery sees
    rowcount 0 and exits without writing a row.
  - Terminal transitions guard the same way: outputs and status commit in one
    transaction, and only a worker that still holds the claim can write them
    (`WHERE status IN ('analyzing','ingesting')`). If a reaper already failed
    the job, the rowcount is 0 and the caller rolls back instead of writing
    results into a job the platform has declared dead.
  - The lease (`lease_expires_at`) exists for the reaper, not for the claim:
    a crashed worker cannot release anything, so the claim must expire on a
    clock instead of on a liveness signal we do not have.

Nothing in this module commits except `claim_for_analysis` (a claim with no
transaction of its own would not exist for the next claimer to see).
`finish_job` / `fail_job` deliberately do NOT commit: outputs and status must
land in the caller's transaction.
"""
from __future__ import annotations

import os
import socket
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob, JobStatus

# Identifies *this process* for lease diagnostics ("which worker held it?").
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

_ACTIVE_STATUSES = (JobStatus.INGESTING.value, JobStatus.ANALYZING.value)
_CLAIMABLE_STATUSES = (JobStatus.PENDING.value, JobStatus.FAILED.value)


async def claim_for_analysis(
    db: AsyncSession,
    job_id: str,
    *,
    worker_id: str | None = None,
    lease_seconds: int | None = None,
) -> AnalysisJob | None:
    """Atomically take a pending/failed job for analysis.

    Returns the claimed row, or None when someone else already holds it (or
    the job does not exist). The UPDATE and its commit are the claim — there
    is no window between "checked" and "claimed".
    """
    from app.config import get_settings

    if lease_seconds is None:
        lease_seconds = get_settings().job_lease_seconds
    now = datetime.now(UTC)
    stmt = (
        update(AnalysisJob)
        .where(
            AnalysisJob.id == job_id,
            AnalysisJob.status.in_(_CLAIMABLE_STATUSES),
        )
        .values(
            status=JobStatus.ANALYZING.value,
            locked_by=worker_id or WORKER_ID,
            locked_at=now,
            lease_expires_at=now + timedelta(seconds=lease_seconds),
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(stmt)
    await db.commit()
    if result.rowcount != 1:
        return None
    return await db.get(AnalysisJob, job_id)


_RERUNNABLE_STATUSES = (JobStatus.COMPLETED.value, JobStatus.FAILED.value)


async def reopen_for_rerun(db: AsyncSession, job_id: str) -> bool:
    """Atomically move a finished job back to pending so it is recomputed.

    Rerun = recompute from the source file (DDIA Ch.10): the worker's claim
    then purges the old outputs and writes new ones, with the organisation's
    current category rules applied. `awaiting_review` is not reopened — a
    person holds that one. Does not commit: the caller does, then enqueues.
    """
    now = datetime.now(UTC)
    result = await db.execute(
        update(AnalysisJob)
        .where(
            AnalysisJob.id == job_id,
            AnalysisJob.status.in_(_RERUNNABLE_STATUSES),
        )
        .values(
            status=JobStatus.PENDING.value,
            locked_by=None,
            locked_at=None,
            lease_expires_at=None,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    return result.rowcount == 1


async def mark_enqueue_lease(db: AsyncSession, job_id: str) -> bool:
    """Stamp a pending job as handed to the broker (best-effort).

    Gives the reaper something to expire: without a lease, a job that was
    enqueued but never picked up (worker down, queue lost) stays `pending`
    forever and the user waits on a run that will never come. Jobs nobody
    enqueued — the manual-trigger flow with auto-enqueue off — carry no lease
    and are deliberately never reaped.
    """
    from app.config import get_settings

    now = datetime.now(UTC)
    minutes = get_settings().stale_pending_minutes
    stmt = (
        update(AnalysisJob)
        .where(
            AnalysisJob.id == job_id,
            AnalysisJob.status == JobStatus.PENDING.value,
            AnalysisJob.locked_by.is_(None),
        )
        .values(
            locked_by="enqueue",
            locked_at=now,
            lease_expires_at=now + timedelta(minutes=minutes),
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.rowcount == 1


# What a person reads when a run dies of an exception: one fixed sentence and a stable code. The exception itself
# (paths, SQL, library text) goes to the log, never to the job row or the API.
WORKER_FAILED_CODE = "analiz_basarisiz"
WORKER_FAILED_MESSAGE = (
    "Analiz beklenmeyen bir hatayla durdu. Dosyanızı yeniden çalıştırmayı deneyin; "
    f"sorun sürerse destek ekibine yazın (hata kodu: {WORKER_FAILED_CODE})."
)

STEP_FAILED_CODE = "adim_basarisiz"


def step_failed_message(step: str) -> str:
    """The sentence a step's failure leaves on the job (its `logs` and `error`): which part is missing and what to do.
    The exception is logged by the step (with the job id); it never goes into what the API returns."""
    return (
        f"{step} adımı tamamlanamadı; bu bölümün sonucu eksik. Analizi yeniden çalıştırmayı deneyin; "
        f"sorun sürerse destek ekibine yazın (hata kodu: {STEP_FAILED_CODE})."
    )


SYNC_FAILED_CODE = "baglanti_basarisiz"
_SYNC_RETRY = "Entegrasyonlar sayfasından bağlantıyı kontrol edip yeniden deneyin"
SYNC_MESSAGES = {
    "auth": f"Karşı sistem bağlantı bilgilerinizi reddetti. {_SYNC_RETRY}; gerekirse bağlantıyı yeniden kurun.",
    "config": f"Bağlantı ayarları eksik ya da hatalı. {_SYNC_RETRY}.",
    "unreachable": "Karşı sisteme ulaşılamadı. İnternet bağlantısı ya da karşı sistemin durumu sorun olabilir; biraz sonra yeniden deneyin.",
    "rate_limited": "Karşı sistem çok sık istek yapıldığını bildirdi. Birkaç dakika bekleyip yeniden deneyin.",
    "upstream": "Karşı sistem şu an hata veriyor. Biraz sonra yeniden deneyin; veriniz değişmedi.",
    "stored_secret": "Kayıtlı bağlantı bilgileri okunamadı. Bağlantıyı Entegrasyonlar sayfasından yeniden kurun.",
    "other": f"Veri karşı sistemden alınamadı. {_SYNC_RETRY}; sorun sürerse destek ekibine yazın (hata kodu: {SYNC_FAILED_CODE}).",
}


def sync_failure_kind(exc: BaseException) -> str:
    """What kind of failure a connector or feed pull ended in, from the exception's TYPE and HTTP status only
    (named by class, so this module needs no HTTP client)."""
    from app.connectors.base import ConnectorAuthError, ConnectorConfigError

    if isinstance(exc, ConnectorAuthError):
        return "auth"
    if isinstance(exc, ConnectorConfigError):
        return "config"
    kinds = {c.__name__ for c in type(exc).__mro__}
    if "HTTPStatusError" in kinds:
        code = int(getattr(getattr(exc, "response", None), "status_code", 0) or 0)
        if code in (401, 403):
            return "auth"
        if code == 429:
            return "rate_limited"
        return "upstream" if code >= 500 else "other"
    if kinds & {"TimeoutException", "TransportError", "ConnectionError", "TimeoutError"}:
        return "unreachable"
    return "other"


def sync_failure_message(exc: BaseException) -> str:
    """The sentence a failed pull leaves on the sync run, the connection and the schedule: which kind of failure it was
    and what to do. The exception's own text (an upstream's body, a URL, a path) is logged by the caller, never stored."""
    return SYNC_MESSAGES[sync_failure_kind(exc)]


ENQUEUE_FAILED_MESSAGE = (
    "Dosya yüklendi ancak analiz sırasına alınamadı: işlem kuyruğuna şu an ulaşılamıyor. "
    "Yükleme hakkınız geri verildi; biraz sonra dosyayı yeniden yükleyin."
)


async def fail_unqueued_job(db: AsyncSession, job_id: str, org_id: str | None) -> bool:
    """A job the queue refused: nothing will ever process it, so close it as failed (plain Turkish reason) and give
    the upload back, instead of leaving it `pending` for a run that will not come. Only a still-pending, unclaimed
    job is touched (a worker that did get it is not failed, nor refunded). Commits; True when the job was failed."""
    now = datetime.now(UTC)
    result = await db.execute(
        update(AnalysisJob)
        .where(
            AnalysisJob.id == job_id,
            AnalysisJob.status == JobStatus.PENDING.value,
            AnalysisJob.locked_by.is_(None),
        )
        .values(
            status=JobStatus.FAILED.value, error_message=ENQUEUE_FAILED_MESSAGE,
            completed_at=now, lease_expires_at=None, updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if result.rowcount != 1:
        return False
    if org_id:
        from app.services.usage_meter import return_upload

        job = await db.get(AnalysisJob, job_id)
        await return_upload(db, str(org_id), job_id, job.created_at if job else None)
    return True


async def finish_job(
    db: AsyncSession,
    job_id: str,
    *,
    status: JobStatus,
    values: dict[str, Any] | None = None,
) -> bool:
    """Atomically close an active job with its results.

    Does not commit — the caller adds outputs to the same session so results
    and status are one transaction: either a job has both or neither.
    """
    now = datetime.now(UTC)
    payload: dict[str, Any] = dict(values or {})
    payload.update(
        status=status.value,
        lease_expires_at=None,
        updated_at=now,
    )
    stmt = (
        update(AnalysisJob)
        .where(AnalysisJob.id == job_id, AnalysisJob.status.in_(_ACTIVE_STATUSES))
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(stmt)
    return result.rowcount == 1


async def fail_job(
    db: AsyncSession,
    job_id: str,
    *,
    error: str,
    values: dict[str, Any] | None = None,
) -> bool:
    """Atomically close an active job with a failure. Does not commit
    (see `finish_job`)."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = dict(values or {})
    payload.update(
        status=JobStatus.FAILED.value,
        error_message=error,
        lease_expires_at=None,
        updated_at=now,
    )
    stmt = (
        update(AnalysisJob)
        .where(AnalysisJob.id == job_id, AnalysisJob.status.in_(_ACTIVE_STATUSES))
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(stmt)
    return result.rowcount == 1


async def purge_job_outputs(db: AsyncSession, job_id: str) -> None:
    """Delete everything a previous attempt persisted for this job.

    Makes a re-run an idempotent recompute (DDIA Ch.11): the pipeline is
    allowed to run twice for one job, but the tables must end up holding the
    outputs of the last run — not a union of two. The caller commits, so the
    purge and the new rows are atomic.
    """
    from app.models.anomaly import Anomaly
    from app.models.held_transaction import HeldTransaction
    from app.models.report import Report
    from app.models.transaction import Transaction

    for model in (Transaction, Report, Anomaly):
        await db.execute(
            delete(model).where(model.job_id == job_id).execution_options(
                synchronize_session=False
            )
        )
    # Held rows still waiting are asked again by the new run; the ones a person
    # already released or rejected are the trail of a decision and stay (the new
    # run finds them by row identity and does not ask twice).
    await db.execute(
        delete(HeldTransaction)
        .where(HeldTransaction.job_id == job_id, HeldTransaction.status == "pending")
        .execution_options(synchronize_session=False)
    )
