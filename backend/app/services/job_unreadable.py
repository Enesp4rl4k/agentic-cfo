"""A file nothing could be read from ends the analysis as failed, explained, and writes nothing.

The ingestion step says so with `unreadable` in its result (app.services.ingest.tablo_kontrol). It is
not a held analysis: there is nothing to approve, so no company view, ledger row, decision packet or
"waiting for approval" entry exists for it. The job keeps the code and the headers found (read by
the upload result page, which words them in Turkish); `error_message` carries the same sentence in
plain Turkish for anyone reading the row. A failed job can be re-run from the dashboard unchanged.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob, JobStatus
from app.services.ingest.tablo_kontrol import NO_TRANSACTIONS_READ, Okunamayan
from app.services.job_state import fail_job
from app.services.usage_meter import return_upload
from app.streaming.sse import publish_job_error


async def refuse(db: AsyncSession, job_id: str, result: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    """Close the job as failed with the reason; nothing else of the run is persisted."""
    unreadable = dict(result["unreadable"])
    message = Okunamayan(
        str(unreadable.get("code") or NO_TRANSACTIONS_READ), list(unreadable.get("headers") or []), int(unreadable.get("rows") or 0),
    ).message()
    await db.rollback()
    await fail_job(
        db, job_id, error=message,
        values={
            "logs": [{"step": lg.step, "ok": lg.ok, "detail": lg.detail, "confidence": lg.confidence} for lg in result.get("logs") or []],
            "result_metadata": {**meta, "unreadable": unreadable},
            "awaiting_review": False,
            "completed_at": datetime.now(UTC),
        },
    )
    await db.commit()
    job = await db.get(AnalysisJob, job_id)
    if job is not None and job.org_id:  # it gave the company nothing: its quota goes back, once (usage_meter.return_upload)
        await return_upload(db, str(job.org_id), job_id, job.created_at)
    await publish_job_error(job_id, message)
    return {"ok": False, "job_id": job_id, "status": str(JobStatus.FAILED), "retryable": False, "unreadable": unreadable.get("code")}
