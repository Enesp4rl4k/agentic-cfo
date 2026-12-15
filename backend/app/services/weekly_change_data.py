"""What the books learned and what people decided since the picture the owner was last shown.

"Yeni veri" is the honesty row of `weekly_change`: files uploaded, rows added, rows waiting for a person. A
difference elsewhere that comes from these is labelled so there. `decisions_since` lists what people decided
(the system's own holds are not decisions by a person, so they are left out).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob
from app.models.canonical_transaction import CanonicalTransaction, money_rows
from app.models.decision import Decision
from app.models.held_transaction import PENDING, HeldTransaction
from app.services import decisions
from app.services.decision_history_labels import KIND_LABELS
from app.services.weekly_change_items import RECORD_LIMIT, aware


async def uploads_since(db: AsyncSession, org_id: str, cutoff: datetime) -> list[AnalysisJob]:
    rows = await db.execute(
        select(AnalysisJob).where(AnalysisJob.org_id == org_id, AnalysisJob.created_at > cutoff)
        .order_by(AnalysisJob.created_at, AnalysisJob.id)
    )
    return list(rows.scalars())


async def _rows_added(db: AsyncSession, org_id: str, cutoff: datetime) -> dict[str | None, int]:
    rows = await db.execute(
        select(CanonicalTransaction.source_job_id, func.count()).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.created_at > cutoff, money_rows()
        ).group_by(CanonicalTransaction.source_job_id)
    )
    return {job: int(n) for job, n in rows.all()}


async def _count_held(db: AsyncSession, org_id: str, *clauses: Any) -> int:
    stmt = select(func.count()).select_from(HeldTransaction).where(HeldTransaction.org_id == org_id, *clauses)
    return int((await db.execute(stmt)).scalar() or 0)


async def new_data(db: AsyncSession, org_id: str, cutoff: datetime, jobs: list[AnalysisJob]) -> dict[str, Any]:
    added = await _rows_added(db, org_id, cutoff)
    pending_now = await _count_held(db, org_id, HeldTransaction.status == PENDING)
    pending_new = await _count_held(db, org_id, HeldTransaction.status == PENDING, HeldTransaction.created_at > cutoff)
    resolved = await _count_held(db, org_id, HeldTransaction.resolved_at.is_not(None), HeldTransaction.resolved_at > cutoff)
    records = [
        {"id": j.id, "label": j.filename, "status": j.status, "created_at": aware(j.created_at).isoformat(),
         "rows_added": added.get(j.id, 0), "path": "/upload"}
        for j in jobs[:RECORD_LIMIT]
    ]
    return {
        "files": {"count": len(jobs), "records": records, "more": max(0, len(jobs) - RECORD_LIMIT)},
        "rows_added": sum(added.values()),
        "rows_without_file": added.get(None, 0),
        "waiting": {"now": pending_now, "new_since": pending_new, "resolved_since": resolved, "path": "/bekleyen-kayitlar"},
        "is_empty": not jobs and not added and not pending_now and not resolved,
    }


def _decision_record(d: Decision) -> dict[str, Any]:
    return {
        "id": d.id, "kind": d.kind, "label": KIND_LABELS.get(d.kind, d.kind), "outcome": d.outcome,
        "decided_at": d.decided_at.isoformat(), "path": "/kararlar",
    }


async def decisions_since(
    db: AsyncSession, org_id: str, cutoff: datetime, kinds: frozenset[str] | None
) -> dict[str, Any]:
    """Decisions a person took after `cutoff`, newest first, kinds the caller may read (None = all)."""
    rows, _ = await decisions.list_decisions(db, org_id, since=cutoff, kinds=kinds, limit=500)
    human = [d for d in rows if d.decided_via == "human"]
    by_kind: dict[str, int] = {}
    for d in human:
        by_kind[d.kind] = by_kind.get(d.kind, 0) + 1
    return {
        "restricted": False,
        "count": len(human),
        "by_kind": [{"kind": k, "label": KIND_LABELS.get(k, k), "count": n} for k, n in sorted(by_kind.items())],
        "records": [_decision_record(d) for d in human[:RECORD_LIMIT]],
        "more": max(0, len(human) - RECORD_LIMIT),
        "path": "/kararlar",
    }
