"""Analyses waiting for a person: why each was held, and the owner's answer.

A run that ends `awaiting_review` finished its work but is not the company's yet:
the confidence gate (or a step that asked for a person) held it. Until someone
decides, the company view, the ledger append and the cash radar do not use it.

This module only describes ("why was it held?") and records the answer; the
routes in `app.api.analysis` and the setup page's facts (`app.api.baslangic`)
both read it, so a held analysis is described once. Wording lives in the frontend:
reasons are codes with their numbers.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob, JobStatus
from app.platform.policies import CONFIDENCE_AUTO_PROCEED_MIN

# Reason codes, in the order a person should read them.
CONFIDENCE_LOW = "confidence_low"
WEAKEST_STEP = "weakest_step"
STEP_FLAGGED = "step_flagged"
ROWS_WAITING = "rows_waiting"
ROWS_RESOLVED = "rows_resolved"
UNSPECIFIED = "unspecified"


def held_by(result: dict[str, Any]) -> dict[str, Any] | None:
    """What the finished run says held it: its weakest step, with the step's own words.

    The run's logs say a step "was ok"; the gate's reason is in the confidence breakdown
    (`app.agents.confidence_breakdown`), which is not kept on the job. Saved at the moment the
    run is held, so the person deciding reads the run's own explanation, not a guess.
    """
    breakdown = result.get("confidence_breakdown") or {}
    binding = breakdown.get("binding_constraint")
    if not binding:
        return None
    for component in breakdown.get("components") or []:
        if component.get("step") == binding:
            confidence = component.get("confidence")
            return {
                "step": str(binding),
                "detail": str(component.get("detail") or ""),
                "confidence": float(confidence) if isinstance(confidence, int | float) else None,
            }
    return {"step": str(binding), "detail": "", "confidence": None}


def why_held(job: AnalysisJob, live_held: int | None = None) -> list[dict[str, Any]]:
    """The facts behind a hold, read from what the run itself recorded.

    `live_held` is how many of the file's rows wait for a person NOW (`live_counts`). The run's own record
    (`ingest.held`) is the count at upload time: it is what the upload summary said then, not what is still
    true once the rows are answered, so a caller that can ask passes the live number and the card never says
    "27 kararınızı bekliyor, 0 kaydedildi" about rows that are already decided.
    """
    meta = job.result_metadata or {}
    reasons: list[dict[str, Any]] = []
    ingest = meta.get("ingest") or {}
    at_upload = int(ingest.get("held") or 0)
    held_rows = at_upload if live_held is None else live_held
    if live_held is not None and at_upload and live_held != at_upload:
        ingest = {**ingest, "summary": ""}      # the stored sentence carries the upload-time counts
    if live_held == 0 and at_upload:
        # Every row the file held has been answered: say that, and keep the reasons that still stand.
        reasons.append({"code": ROWS_RESOLVED, "count": at_upload})
    elif held_rows and not int(ingest.get("processed") or 0) and live_held in (None, at_upload):
        # Every row waits for a person: the run's 0% confidence is only that, not a judgement of the file.
        return [{"code": ROWS_WAITING, "count": held_rows, "all_rows": True, "summary": str(ingest.get("summary") or "")}]
    # The run recorded that every row of the file waited (its ingest step is logged `held`): its 0% confidence and its
    # "not ok" step are only that. Once some rows are answered `processed` is no longer 0, so the logs, which keep the
    # state at the run, are what remembers it; without this a file with rows waiting read "step failed, 0%".
    every_row_waited = any(
        isinstance(log, dict) and log.get("status") == "held" and log.get("step") == "data_ingestion" for log in job.logs or []
    )
    below_gate = job.min_confidence is not None and float(job.min_confidence) < CONFIDENCE_AUTO_PROCEED_MIN
    if below_gate and every_row_waited and float(job.min_confidence) <= 0.0:  # type: ignore[arg-type]
        below_gate = False
    if below_gate:
        reasons.append({
            "code": CONFIDENCE_LOW,
            "min_confidence": float(job.min_confidence),  # type: ignore[arg-type]
            "threshold": CONFIDENCE_AUTO_PROCEED_MIN,
        })
    weakest = meta.get("held_by")
    if isinstance(weakest, dict) and weakest.get("step") and not (every_row_waited and weakest.get("step") == "data_ingestion"):
        reasons.append({"code": WEAKEST_STEP, **weakest})
    for log in job.logs or []:
        # A failed step other than the verifier (whose message is the gate itself).
        if isinstance(log, dict) and log.get("ok") is False and log.get("step") != "verifier" and log.get("status") != "held":
            reasons.append({
                "code": STEP_FLAGGED,
                "step": str(log.get("step") or ""),
                "detail": str(log.get("detail") or ""),
            })
    if held_rows:
        reasons.append({"code": ROWS_WAITING, "count": held_rows, "all_rows": False, "summary": str(ingest.get("summary") or "")})
    return reasons or [{"code": UNSPECIFIED}]


def proves_balance(job: AnalysisJob) -> bool:
    """True when the run read a statement whose running balances chain."""
    return bool((job.result_metadata or {}).get("closing_balance"))


def balance_future_date(job: AnalysisJob) -> str | None:
    """The statement's closing day when it lies after the business day: such a statement sets no opening cash today
    (`account_cluster.future_split`: "tarih geldiğinde hesaba katılır"), so the approval screen must not promise it."""
    from app.core.clock import business_today

    day = str(((job.result_metadata or {}).get("closing_balance") or {}).get("date") or "")[:10]
    return day if day and day > business_today().isoformat() else None


def has_no_rows(job: AnalysisJob) -> bool:
    """True when the run itself recorded that it booked nothing and holds nothing (`ingest`: processed 0, held 0).

    A run whose record does not say so is not judged empty: the held list and the approval never guess.
    """
    ingest = (job.result_metadata or {}).get("ingest")
    return isinstance(ingest, dict) and not int(ingest.get("processed") or 0) and not int(ingest.get("held") or 0)


async def live_counts(db: AsyncSession, org_id: str | None, job_ids: list[str], status: str | None = None) -> dict[str, int]:
    """Rows of each job that wait for a person now (status pending, or the `status` asked for); a job with none maps to 0."""
    if not org_id or not job_ids:
        return {}
    from sqlalchemy import func

    from app.models.held_transaction import PENDING, HeldTransaction

    found = dict((await db.execute(
        select(HeldTransaction.job_id, func.count())
        .where(HeldTransaction.org_id == org_id, HeldTransaction.status == (status or PENDING), HeldTransaction.job_id.in_(job_ids))
        .group_by(HeldTransaction.job_id)
    )).all())
    return {j: int(found.get(j) or 0) for j in job_ids}


def ingest_now(ingest: dict[str, Any] | None, waiting: int | None, released: int) -> dict[str, Any] | None:
    """The upload's row counts as they stand now: the rows still waiting, and the saved ones including those a person
    released since. The run recorded the counts of the upload moment; shown as they were they said "6 waiting, 0 saved"
    next to a list that already read 5 waiting. Without a live count (None) the record is returned as it is."""
    if not ingest or waiting is None:
        return ingest
    at_upload = int(ingest.get("held") or 0)
    if waiting == at_upload:
        return ingest
    return {**ingest, "held": waiting, "processed": int(ingest.get("processed") or 0) + released, "summary": ""}


def describe(job: AnalysisJob, live_held: int | None = None) -> dict[str, Any]:
    """`can_approve` is false for an analysis that recorded no row at all: there is nothing to approve."""
    return {
        "can_approve": not has_no_rows(job),
        "id": job.id,
        "filename": job.filename,
        "min_confidence": float(job.min_confidence) if job.min_confidence is not None else None,
        "reasons": why_held(job, live_held),
        "proves_balance": proves_balance(job),
        "balance_future_date": balance_future_date(job),
        "created_at": job.created_at.isoformat() if job.created_at else None,
    }


def _scope(org_id: str | None, user_id: str):  # type: ignore[no-untyped-def]
    return AnalysisJob.org_id == org_id if org_id else AnalysisJob.user_id == user_id


async def list_held(db: AsyncSession, org_id: str | None, user_id: str) -> list[AnalysisJob]:
    """Analyses of this company (or, with no company, this user's) awaiting a decision, oldest first."""
    rows = await db.execute(
        select(AnalysisJob)
        .where(
            _scope(org_id, user_id),
            AnalysisJob.status == JobStatus.AWAITING_REVIEW,
        )
        .order_by(AnalysisJob.created_at, AnalysisJob.id)
    )
    return list(rows.scalars().all())
