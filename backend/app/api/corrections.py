"""
Corrections API — PATCH /transactions/{id}/category

User corrects a transaction's category. We:
1. Update the transaction record
2. Carry it into the company ledger (same DB transaction; services/ledger_correction.py)
3. Persist a CategoryRule (learn from correction)
4. Return the updated transaction
"""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import load_owned_job, require_writer
from app.api.auth import get_current_user
from app.database import get_db
from app.models.decision import DecidedVia, DecisionKind
from app.models.transaction import Transaction
from app.models.user import User
from app.services.classifier import learn
from app.services.decisions import record_decision
from app.services.ledger_correction import CorrectionConflict, apply_category_correction

router = APIRouter()

VALID_CATEGORIES = {
    "revenue", "cogs", "salary", "rent", "utilities",
    "marketing", "technology", "tax", "loan",
    "other_expense", "other_income", "tax_payment", "transfer",
}


class CategoryCorrectionRequest(BaseModel):
    category: str
    apply_always: bool = False   # "Apply this rule for all future transactions from this vendor"


@router.patch("/transactions/{transaction_id}/category",
    dependencies=[Depends(require_writer)])
async def correct_category(
    transaction_id: str,
    body: CategoryCorrectionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Correct a transaction's category and optionally save a rule
    so future transactions from the same vendor are auto-categorized.
    """
    if body.category not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Geçersiz kategori: '{body.category}'. Geçerli kategoriler: {', '.join(sorted(VALID_CATEGORIES))}",
        )

    tx = await db.get(Transaction, transaction_id)
    if not tx:
        raise HTTPException(status_code=404, detail="İşlem bulunamadı.")
    job = await load_owned_job(db, tx.job_id, current_user)

    old_category = tx.category
    tx.category = body.category
    tx.category_source = "user_edit"
    org_id = str(job.org_id) if job.org_id else None
    # The ledger row with the same source_record_id follows, in the same database
    # transaction (plan v10 G3): P&L, company_rows and the cash radar read the ledger.
    try:
        ledger = await apply_category_correction(db, tx, org_id, body.category, current_user)
    except CorrectionConflict as exc:
        await db.rollback()
        raise HTTPException(
            status_code=409, detail="Aynı kayıt şu anda başka bir düzeltmeyle güncelleniyor; tekrar deneyin."
        ) from exc
    correction_id: str | None = None
    if org_id:
        # In the same transaction as the correction (and the ledger row that follows it): the owner's
        # answer and the change it made commit together or not at all.
        evidence = [{"type": "transaction", "id": str(tx.id)}, {"type": "analysis_job", "id": str(tx.job_id)}]
        if ledger.get("source_record_id"):
            evidence.append({"type": "ledger_source_record", "id": str(ledger["source_record_id"])})
        correction = await record_decision(
            db, org_id=org_id, kind=DecisionKind.CATEGORY_CORRECTION, target_type="transaction",
            target_id=str(tx.id), outcome="corrected", decided_via=DecidedVia.HUMAN, decided_by=str(current_user.id),
            evidence_refs=evidence, before={"category": old_category}, after={"category": body.category},
        )
        correction_id = str(correction.id)
    await db.commit()
    if org_id and ledger["ledger"] in ("updated", "booked_in_open_month"):
        # The ledger moved, so the company's persisted view (P&L, Command Center) follows,
        # as after every decision on the ledger (api/ledger.py `_refresh_view`).
        from app.core.background import spawn
        from app.post_completion import refresh_company_view_detached

        spawn(refresh_company_view_detached(org_id), name=f"ledger-view-{org_id[:8]}")

    # Persist learning rule
    rule = await learn(
        description=tx.description or "",
        vendor=tx.vendor,
        new_category=body.category,
        apply_always=body.apply_always,
        db=db,
        # The rule belongs to the company whose transaction was corrected.
        org_id=org_id,
    )

    if body.apply_always and org_id:
        # "Apply always" hands the next uploads to a rule: a standing automation, so its own record,
        # pointing at the correction that taught it.
        await record_decision(
            db, org_id=org_id, kind=DecisionKind.AUTOMATION_RULE_CHANGE, target_type="category_rule",
            target_id=str(rule.id), outcome="enabled", decided_via=DecidedVia.HUMAN, decided_by=str(current_user.id),
            evidence_refs=[{"type": "decision", "id": correction_id}] if correction_id else None,
            after={"category": body.category, "vendor": rule.vendor_match, "keyword": rule.keyword_match},
        )
        await db.commit()

    # A standing rule changes every analysis it matches, but their dashboards
    # were derived from the old categories. Say which ones, so the UI can offer
    # to recompute them (POST /analysis/{id}/rerun) — rows are not patched in
    # place, because a derived view patched by hand drifts from its source.
    affected: list[str] = []
    if body.apply_always and org_id:
        found = set(await _jobs_matching_rule(db, org_id, rule))
        # This job's dashboard predates the correction too; a rerun re-applies
        # the rule to the row just edited.
        if job.status in ("completed", "failed"):
            found.add(str(job.id))
        affected = sorted(found)

    return {
        "data": {
            "transaction_id": transaction_id,
            "old_category": old_category,
            "new_category": body.category,
            "ledger": ledger["ledger"],
            "rule_saved": body.apply_always,
            "affected_job_ids": affected,
        },
        "error": None,
    }


async def _jobs_matching_rule(db: AsyncSession, org_id: str, rule: Any) -> list[str]:
    """Completed/failed jobs of the org with a row the rule would recategorise."""
    from sqlalchemy import select

    from app.models.analysis_job import AnalysisJob, JobStatus
    from app.services.classifier import RuleSpec, match_rule

    spec = [RuleSpec(
        id=str(rule.id), category=rule.category,
        vendor=rule.vendor_match or None, keyword=rule.keyword_match or None,
    )]
    rows = (
        await db.execute(
            select(Transaction.job_id, Transaction.vendor, Transaction.description)
            .join(AnalysisJob, AnalysisJob.id == Transaction.job_id)
            .where(
                AnalysisJob.org_id == org_id,
                AnalysisJob.status.in_([JobStatus.COMPLETED.value, JobStatus.FAILED.value]),
                Transaction.category != rule.category,
            )
        )
    ).all()
    jobs = {
        job_id for job_id, vendor, desc in rows
        if match_rule(spec, vendor=vendor, description=desc)
    }
    return sorted(jobs)


@router.get("/transactions/{transaction_id}")
async def get_transaction(
    transaction_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get a single transaction by ID."""
    tx = await db.get(Transaction, transaction_id)
    if not tx:
        raise HTTPException(status_code=404, detail="İşlem bulunamadı.")
    await load_owned_job(db, tx.job_id, current_user)
    return {
        "data": {
            "id": tx.id,
            "job_id": tx.job_id,
            "amount_cents": tx.amount_kurus,
            "currency": tx.currency,
            "type": tx.type,
            "category": tx.category,
            "description": tx.description,
            "vendor": tx.vendor,
            "transaction_date": tx.transaction_date.isoformat() if tx.transaction_date else None,
            "confidence": float(tx.confidence) if tx.confidence is not None else None,
        },
        "error": None,
    }
