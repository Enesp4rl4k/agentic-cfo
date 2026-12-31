from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import require_contributor, require_writer
from app.api.auth import get_current_user
from app.api.payload_limits import AnalyzeRequest
from app.database import get_db
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision import DecidedVia, DecisionKind
from app.models.transaction import Transaction
from app.models.user import User
from app.services import held_analysis
from app.services.decisions import record_decision
from app.services.ingest_totals import with_totals

router = APIRouter()

NO_ROWS_TEXT = "Bu dosyadan okunabilen kayıt yok; onaylanacak ya da karar verilecek bir şey yok."


def _check_job_access(job: AnalysisJob, user: User) -> None:
    """Raise 404 unless the user owns this job.

    Delegates to `app.api.access`. The old test skipped itself when either
    side had no organisation — a user without one reached every job.
    """
    from app.api.access import ensure_tenant

    ensure_tenant(user, org_id=job.org_id, user_id=job.user_id)


@router.post("/analyze/{job_id}",
    dependencies=[Depends(require_contributor)])
async def start_analysis(
    job_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    body: AnalyzeRequest | None = None,
) -> dict:
    """
    Trigger CFO analysis pipeline for an uploaded job.
    Job is enqueued into Redis via ARQ — survives application restarts.

    Optionally provide budget_input for budget vs actual comparison:
    {
      "budget_input": {
        "items": [{"category": "salary", "budgeted": 500000}],
        "period": "2024-01"
      }
    }

    Duplicate protection is two-layered (DDIA Ch.11):
      - `Idempotency-Key` (optional) dedupes the *dispatch* within an hour —
        a retried HTTP request that got a network error does not enqueue twice.
      - The worker's atomic claim dedupes the *work*: even without the header
        (double-click, two tabs), exactly one delivery runs the pipeline.
    """
    from app.worker import enqueue_analysis

    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)
    if job.status not in (JobStatus.PENDING, JobStatus.FAILED):
        raise HTTPException(
            status_code=409,
            detail="Bu analiz şu anda yeniden çalıştırılamaz; yalnızca bekleyen ya da başarısız olmuş analizler çalıştırılabilir.",
        )

    idem_key = request.headers.get("Idempotency-Key")
    if idem_key:
        deduplicated = await _idempotency_seized(str(current_user.id), idem_key)
        if deduplicated:
            return {
                "data": {"job_id": job_id, "status": "queued", "deduplicated": True},
                "error": None,
            }

    budget_input = body.budget_input if body else None
    await enqueue_analysis(job_id, budget_input)

    return {"data": {"job_id": job_id, "status": "queued"}, "error": None}


@router.post(
    "/analysis/{job_id}/rerun",
    dependencies=[Depends(require_contributor)],
    responses={
        404: {"description": "Analiz bulunamadı."},
        409: {"description": "Job is under review, still running, or its SMMM packet is finalized."},
    },
)
async def rerun_analysis(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Recompute a finished analysis from its file (plan v5 §F0).

    Used after a standing category rule changes: the stored dashboard was
    derived from the old categories and does not change by itself. The rerun
    applies the organisation's current rules. Refused while a person is
    reviewing it, and for a job whose SMMM packet is finalized — a sealed
    record must not drift from the analysis it seals.
    """
    from sqlalchemy import select

    from app.models.defensibility_packet import DefensibilityPacket
    from app.services.job_state import reopen_for_rerun
    from app.worker import enqueue_analysis

    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)

    sealed = (
        await db.execute(
            select(DefensibilityPacket.id).where(
                DefensibilityPacket.job_id == job_id,
                DefensibilityPacket.status == "finalized",
            )
        )
    ).first()
    if sealed:
        raise HTTPException(
            status_code=409,
            detail="Bu analizin SMMM paketi mühürlendi; yeniden çalıştırılamaz.",
        )
    if not await reopen_for_rerun(db, job_id):
        raise HTTPException(
            status_code=409,
            detail="Bu analiz şu anda yeniden çalıştırılamaz; yalnızca tamamlanmış ya da başarısız olmuş analizler yeniden çalıştırılabilir.",
        )
    await db.commit()
    await enqueue_analysis(job_id, None)
    return {"data": {"job_id": job_id, "status": "queued"}, "error": None}


@router.post(
    "/analysis/{job_id}/company-view",
    dependencies=[Depends(require_writer)],
    responses={
        404: {"description": "Analiz bulunamadı."},
        409: {"description": "Job is not completed or has no dashboard."},
    },
)
async def apply_as_company_view(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Make this finished analysis the company's picture, by the person's choice.

    A completed analysis that adds no period (narrower, inside the current
    view) is no longer applied automatically (plan v7 §P0 / W2); this applies
    it on purpose. Server-side only: the stored result of an owned, completed
    job — never a result sent by the client.
    """
    from app.post_completion import (
        apply_company_view,
        cfo_chain_result,
        saved_result,
        spawn_auto_chain,
    )

    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)
    if job.status != JobStatus.COMPLETED or not job.org_id:
        raise HTTPException(status_code=409, detail="Yalnızca tamamlanmış bir analiz şirketin güncel görünümü olabilir.")
    result = await saved_result(job_id, db)
    if not result.get("dashboard_json"):
        raise HTTPException(status_code=409, detail="Bu analizde gösterilecek bir panel yok.")

    # Read before the commit inside apply_company_view expires the row.
    org_id = str(job.org_id)
    chain_result = cfo_chain_result(job_id, result)
    await apply_company_view(job_id, org_id, chain_result, db, force=True)
    await record_decision(
        db, org_id=org_id, kind=DecisionKind.COMPANY_VIEW_ADOPTION, target_type="analysis_job", target_id=job_id,
        outcome="applied", decided_via=DecidedVia.HUMAN, decided_by=str(current_user.id),
    )
    await db.commit()
    spawn_auto_chain(job_id, org_id, chain_result)
    return {"data": {"job_id": job_id, "company_view": True}, "error": None}


async def _idempotency_seized(user_id: str, key: str) -> bool:
    """True when this Idempotency-Key was already used (within the TTL).

    Redis NX is the fast path; with no broker the answer is False — the
    worker's claim still guarantees the work runs once, only the *dispatch*
    may repeat.
    """
    from app.core.redis_client import get_redis, mark_unavailable

    r = await get_redis()
    if r is None:
        return False
    try:
        acquired = await r.set(
            f"idem:analysis:{user_id}:{key[:128]}",
            "1",
            ex=3600,
            nx=True,
        )
    except Exception as exc:
        mark_unavailable(exc)
        return False
    return not bool(acquired)


@router.get("/analyses/held")
async def list_held_analyses(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Analyses of this company waiting for a person's decision, each with why it was held."""
    jobs = await held_analysis.list_held(db, current_user.org_id, current_user.id)
    live = await held_analysis.live_counts(db, current_user.org_id, [j.id for j in jobs])
    return {"data": [held_analysis.describe(j, live.get(j.id)) for j in jobs], "error": None}


def _ledger_pending(job: AnalysisJob) -> bool:
    """A completed analysis whose continuation (ledger append, company view) is still owed or running."""
    from app.services.review_continuation import BEKLIYOR, devam_asamasi

    return job.status == JobStatus.COMPLETED and devam_asamasi(job.result_metadata) == BEKLIYOR


def _no_dashboard_yet(job: AnalysisJob) -> bool:
    """The run saved no report, and asking for one answers 404: it held every row for a person (nothing was computed),
    or a person's answers completed it and its figures are still owed (`review_continuation`). The page does not ask."""
    meta = job.result_metadata or {}
    ingest = meta.get("ingest") or {}
    if job.status == JobStatus.AWAITING_REVIEW:
        return bool(ingest.get("held")) and not int(ingest.get("processed") or 0)
    released = bool((meta.get("review") or {}).get("rows_released_at"))
    return job.status == JobStatus.COMPLETED and released and _ledger_pending(job)


def _ledger_stalled(job: AnalysisJob) -> bool:
    """The continuation is owed but nothing finished it in time (failed or lost); the reaper retries it."""
    from app.services.review_continuation import devam_asamasi

    return job.status == JobStatus.COMPLETED and devam_asamasi(job.result_metadata) == "takildi"


@router.get("/analysis/{job_id}")
async def get_analysis_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Poll job status and get logs."""
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)
    return {
        "data": {
            "job_id": job.id,
            "status": job.status,
            "filename": job.filename,
            "awaiting_review": job.awaiting_review,
            "min_confidence": float(job.min_confidence) if job.min_confidence is not None else None,
            # What this upload added to the company ledger; None until it finished.
            "ledger": (job.result_metadata or {}).get("ledger"),
            # True from the moment the analysis reads "completed" until its rows are in the company ledger:
            # the radar, the runway and the Monday briefing read the ledger, so they do not count this upload yet.
            "ledger_pending": _ledger_pending(job),
            # No report exists yet and none is coming until a person answers: the page does not request one (a 404).
            "no_dashboard_yet": _no_dashboard_yet(job),
            # Owed but stuck (failed or lost): not "updating", and the screen says so instead of waiting for ever.
            "ledger_stalled": _ledger_stalled(job),
            # "N kayıt işlendi, M kayıt incelemenizi bekliyor", the rows without a
            # readable date, the rows whose currency was assumed.
            "ingest": await with_totals(db, job, (job.result_metadata or {}).get("ingest")),
            "company_view": (job.result_metadata or {}).get("company_view"),
            "logs": job.logs or [],
            "error": job.error_message,
            # A file nothing could be read from (code, headers found, kinds expected): the page words it in Turkish.
            "unreadable": (job.result_metadata or {}).get("unreadable"),
            "created_at": job.created_at.isoformat(),
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        },
        "error": None,
    }


@router.post("/analysis/{job_id}/approve",
    dependencies=[Depends(require_writer)])
async def approve_review(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Human approval of a result held by the confidence gate.

    The analysis already ran and its results are saved; what the gate held back
    is everything that acts on them — company context, the command center's
    snapshot, the auto-chain. Approval marks the job completed, records who
    approved it, and runs that held step from the saved results.

    It used to set the job back to PENDING and nothing else: nothing re-ran
    it, so an approved analysis sat "pending" forever and never reached the
    command center.
    """
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)
    if not job.awaiting_review:
        raise HTTPException(status_code=409, detail="Analiz şu anda onay beklemiyor.")
    if held_analysis.has_no_rows(job):
        raise HTTPException(status_code=409, detail=NO_ROWS_TEXT)
    now = datetime.now(UTC)
    meta = dict(job.result_metadata or {})
    # `devam` is the durable record that the held continuation is owed; it is
    # set in the same UPDATE that completes the job and cleared to "tamam" by
    # the continuation (app.services.review_continuation).
    meta["review"] = {"approved_by": current_user.id, "approved_at": now.isoformat(),
                      "devam": "bekliyor"}
    # Atomic on the flag, not on the read: two simultaneous approvers both saw
    # `awaiting_review=True`, but only one UPDATE flips it — the second gets
    # rowcount 0 and a 409 instead of two "approved" responses and the held
    # continuation running twice.
    stmt = (
        update(AnalysisJob)
        .where(AnalysisJob.id == job_id, AnalysisJob.org_id == job.org_id, AnalysisJob.awaiting_review.is_(True))
        .values(
            awaiting_review=False,
            status=JobStatus.COMPLETED,
            updated_at=now,
            result_metadata=meta,
        )
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(stmt)
    if result.rowcount != 1:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Analiz şu anda onay beklemiyor.")
    # The decision commits with the status it records, or neither does.
    await _record_review_decision(db, job, current_user, "approved", None)
    await db.commit()

    if job.org_id:
        # Off the request (it reruns the semantic snapshot and the chain, ~20s
        # in a live run) and durable: queued under a per-job id, recovered by
        # the reaper if it never reports done.
        from app.services.review_continuation import devami_baslat

        await devami_baslat(job_id)
    return {"data": {"job_id": job_id, "approved": True, "status": JobStatus.COMPLETED.value}, "error": None}


class RejectBody(BaseModel):
    reason: str | None = None


@router.post("/analysis/{job_id}/reject",
    dependencies=[Depends(require_writer)])
async def reject_review(
    job_id: str,
    body: RejectBody | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """A person refuses a held analysis: it stays on record as failed, out of the company view.

    Nothing of it reached the ledger, the company view or the radar while it was held, so
    refusing it removes nothing; the file can be uploaded again.
    """
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)
    if not job.awaiting_review:
        raise HTTPException(status_code=409, detail="Analiz şu anda onay beklemiyor.")
    if held_analysis.has_no_rows(job):
        raise HTTPException(status_code=409, detail=NO_ROWS_TEXT)
    now = datetime.now(UTC)
    reason = (body.reason.strip() if body and body.reason else "") or None
    meta = dict(job.result_metadata or {})
    meta["review"] = {"rejected_by": current_user.id, "rejected_at": now.isoformat(), "reason": reason}
    result = await db.execute(
        update(AnalysisJob)
        .where(AnalysisJob.id == job_id, AnalysisJob.org_id == job.org_id, AnalysisJob.awaiting_review.is_(True))
        .values(
            awaiting_review=False,
            status=JobStatus.FAILED,
            # The person's own words, or nothing: no sentence is written in their name. The screens
            # show a missing reason as "Gerekçe belirtilmedi" (the decision record's reason is null).
            error_message=reason,
            updated_at=now,
            result_metadata=meta,
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Analiz şu anda onay beklemiyor.")
    await _record_review_decision(db, job, current_user, "rejected", reason)
    await db.commit()
    return {"data": {"job_id": job_id, "approved": False, "status": JobStatus.FAILED.value}, "error": None}


async def _record_review_decision(
    db: AsyncSession, job: AnalysisJob, user: User, outcome: str, reason: str | None
) -> None:
    """The held run's release is a decision of a person: who, when, on which analysis."""
    if not job.org_id:
        return
    from app.models.decision import DecidedVia, DecisionKind
    from app.services.decisions import record_decision
    from app.services.held_analysis import why_held

    await record_decision(
        db,
        org_id=job.org_id,
        kind=DecisionKind.HELD_RUN_RELEASE,
        target_type="analysis_job",
        target_id=job.id,
        outcome=outcome,
        decided_via=DecidedVia.HUMAN,
        decided_by=user.id,
        reason=reason,
        evidence_refs=[{"type": "analysis_job", "id": job.id}],
        before={"status": JobStatus.AWAITING_REVIEW.value, "reasons": [r["code"] for r in why_held(job)]},
        after={"status": JobStatus.COMPLETED.value if outcome == "approved" else JobStatus.FAILED.value},
    )


@router.get("/analysis/{job_id}/decision-packet")
async def get_decision_packet(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The review moment in one response: situation, options with their
    computed consequences, real data freshness, and this org's precedent.

    Deterministic and read-only — no LLM in the path, so it cannot
    hallucinate a number the manager is about to act on, and it is safe
    to call repeatedly while they keep thinking. A job still mid-run →
    409: there is nothing to decide yet.
    """
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)

    from app.services.decision_packet import RUNNING_STATUSES, build_decision_packet

    if (job.result_metadata or {}).get("unreadable") or (job.awaiting_review and held_analysis.has_no_rows(job)):
        raise HTTPException(status_code=409, detail=NO_ROWS_TEXT)

    if str(job.status) in RUNNING_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=(
                "Analiz henüz tamamlanmadı — karar paketi sonuçlar "
                "hazır olduğunda oluşur."
            ),
        )

    packet = await build_decision_packet(db, job)
    return {"data": packet, "error": None}


@router.get("/jobs")
async def list_jobs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = 20,
) -> dict[str, Any]:
    """List the most recent analysis jobs for the current org."""
    q = select(AnalysisJob).order_by(desc(AnalysisJob.created_at)).limit(limit)
    # Scoped to the org — and, for a user without one, to their own jobs.
    # The filter used to be skipped instead, listing every organisation's.
    if current_user.org_id:
        q = q.where(AnalysisJob.org_id == current_user.org_id)
    else:
        q = q.where(AnalysisJob.user_id == current_user.id)
    result = await db.execute(q)
    jobs = result.scalars().all()
    return {
        "data": [
            {
                "job_id": j.id,
                "status": j.status,
                "filename": j.filename,
                "created_at": j.created_at.isoformat(),
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
                # Refused before any analysis (nothing could be read from the file): not an analysis to list.
                "unreadable": bool((j.result_metadata or {}).get("unreadable")),
            }
            for j in jobs
        ],
        "error": None,
    }


@router.get("/analysis/{job_id}/transactions")
async def list_transactions(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """List all transactions for a job (paginated)."""
    from sqlalchemy import func

    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)

    # Total count
    count_result = await db.execute(
        select(func.count()).select_from(Transaction).where(Transaction.job_id == job_id)
    )
    total = count_result.scalar() or 0

    # Paginated rows — nulls last for missing dates
    from sqlalchemy import nullslast
    result = await db.execute(
        select(Transaction)
        .where(Transaction.job_id == job_id)
        .order_by(nullslast(Transaction.transaction_date.desc()))
        .limit(limit)
        .offset(offset)
    )
    txs = result.scalars().all()

    # How this list's currencies are read: the same effective-base rule every surface uses, over the whole
    # job (not the page). The list itself holds every row, each in its own currency, nothing left out.
    from app.core.currency_totals import effective_base
    from app.services.ledger import confirmed_base_of
    from app.services.transaction_totals import job_currency_totals

    job_counts = {
        str(c): int(n) for c, n in (await db.execute(
            select(Transaction.currency, func.count()).where(Transaction.job_id == job_id)
            .group_by(Transaction.currency)
        )).all()
    }
    base = effective_base(await confirmed_base_of(db, str(job.org_id)) if job.org_id else None, job_counts)

    return {
        "data": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "base": base.as_dict(),
            "totals": await job_currency_totals(db, job_id),  # every row of the job, never just this page
            "truncated": offset > 0 or len(txs) < total,      # the page is not the whole list: the screen says so
            "transactions": [
                {
                    "id": tx.id,
                    "job_id": tx.job_id,
                    "amount_cents": tx.amount_kurus,
                    "currency": tx.currency,
                    # True: the document did not say, the organisation's base currency was assumed.
                    "currency_assumed": bool(tx.currency_assumed),
                    "type": tx.type,
                    "category": tx.category,
                    "description": tx.description,
                    "vendor": tx.vendor,
                    "transaction_date": tx.transaction_date.isoformat() if tx.transaction_date else None,
                    "confidence": float(tx.confidence) if tx.confidence is not None else None,
                    # "user_rule" / "user_edit" / None — the user's own
                    # correction decided the category (plan v5 §F0).
                    "category_source": tx.category_source,
                    # The source's Tekdüzen Hesap Planı account, when it named one.
                    "account_code": tx.account_code,
                    # Provenance. Each was persisted and none was returned, so
                    # the one screen a reviewer reads could not say why a row
                    # was held: that its date was invented, what the source
                    # document stated for tax, or what the parser noted.
                    "date_is_estimated": bool(tx.date_is_estimated),
                    "kdv_cents": tx.kdv_kurus,
                    "stopaj_cents": tx.stopaj_kurus,
                    "raw_text": tx.raw_text,
                }
                for tx in txs
            ],
        },
        "error": None,
    }
