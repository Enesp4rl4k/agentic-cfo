"""Where an upload's rows stand against the company's totals, said as the ledger holds them now.

The ingest summary counts the rows the reader accepted ("5 kaydedildi"). Accepted is not in the totals: a run the
confidence gate holds writes nothing to the ledger until a person approves it, and a row of a finished run can wait for the
account question (`account_question`). So the screen is told, next to the reader's counts, how many rows of the upload are
in the totals, how many wait for approval and how many wait for a question:

    state "awaiting_approval": the run is held; none of its rows is in a total yet
    state "adding":            approved or finished, the ledger is still being written
    state "added":             the ledger's own count for the upload (`active`, `held_duplicates`, `excluded`)
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.canonical_transaction import CanonicalTransaction


async def with_totals(db: AsyncSession, job: AnalysisJob, ingest: dict[str, Any] | None) -> dict[str, Any] | None:
    """`ingest` with a `totals` entry; unchanged when the job has no row counts or is neither held nor completed."""
    if not ingest or not ingest.get("rows_read"):
        return ingest
    if job.status == JobStatus.AWAITING_REVIEW:
        return {**ingest, "totals": {"state": "awaiting_approval", "active": 0, "held_duplicates": 0, "excluded": 0, "already": 0}}
    if job.status != JobStatus.COMPLETED:
        return ingest
    from app.services.review_continuation import BEKLIYOR, devam_asamasi

    meta = job.result_metadata or {}
    rows = await db.execute(
        select(CanonicalTransaction.ledger_status, func.count()).where(CanonicalTransaction.source_job_id == job.id)
        .group_by(CanonicalTransaction.ledger_status)
    )
    by_status = {str(s): int(n) for s, n in rows.all()}
    pending = devam_asamasi(meta) == BEKLIYOR or "ledger" not in meta
    return {**ingest, "totals": {
        "state": "adding" if pending else "added",
        "active": by_status.get("active", 0),
        "held_duplicates": by_status.get("possible_duplicate", 0),
        "excluded": by_status.get("excluded", 0),
        "already": int((meta.get("ledger") or {}).get("already") or 0),
        # Lines an earlier reading of this document had booked: taken out while they wait, or left in (`eski_okuma`).
        **{k: n for k in ("eski_okuma_ayrilan", "eski_okuma_kalan") if (n := int((meta.get("ledger") or {}).get(k) or 0))},
    }}
