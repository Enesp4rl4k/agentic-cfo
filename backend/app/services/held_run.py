"""Bir dosyanın TÜM satırları bekletildiyse, satırlar serbest bırakılınca koşu da tamamlanır.

Hiçbir satırı kabul edilmeyen bir yükleme `awaiting_review` bitiyordu (neden: yalnızca "satırlar bir kişiyi bekliyor",
`held_analysis.why_held`). Sahip satırları serbest bırakınca (ör. açık fatura listesinde "Alacak sütunu size ödenecek
tutar mı?" sorusuna cevap) satırlar işlem olarak yazılıyordu ama koşu `awaiting_review` kaldığı için deftere eklenmiyordu:
`ledger.append_job` yalnız TAMAMLANMIŞ koşuyu ekler. Açık kalem, radar ve `/bu-hafta` boş kalıyordu, sahip işin bittiğini
sanıyordu. Burada koşu, onayın kendisiyle aynı yolla (`/analysis/{id}/approve`) tamamlanır; nedeni güven eşiği ya da
başka bir adım olan bir koşuya DOKUNULMAZ (onu yalnız onay ekranı serbest bırakır).
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision import DecidedVia, DecisionKind
from app.services.decisions import record_decision
from app.services.held_analysis import ROWS_WAITING, why_held
from app.services.review_continuation import BEKLIYOR


def _only_rows_wait(job: AnalysisJob) -> bool:
    reasons = why_held(job)
    return len(reasons) == 1 and reasons[0]["code"] == ROWS_WAITING and bool(reasons[0].get("all_rows"))


async def complete_released_runs(db: AsyncSession, org_id: str, user_id: str, jobs: set[str]) -> list[str]:
    """Complete the held runs of which a person has just released rows. No commit; returns the completed job ids."""
    done: list[str] = []
    for job_id in sorted(jobs):
        job = await db.get(AnalysisJob, job_id)
        if job is None or str(job.org_id) != org_id or job.status != JobStatus.AWAITING_REVIEW or not _only_rows_wait(job):
            continue
        now = datetime.now(UTC)
        meta = dict(job.result_metadata or {})
        meta["review"] = {"rows_released_by": user_id, "rows_released_at": now.isoformat(),
                          "devam": BEKLIYOR, "devam_istendi": now.isoformat()}
        won = await db.execute(
            update(AnalysisJob)
            .where(AnalysisJob.id == job_id, AnalysisJob.org_id == org_id, AnalysisJob.awaiting_review.is_(True))
            .values(awaiting_review=False, status=JobStatus.COMPLETED, updated_at=now, result_metadata=meta)
            .execution_options(synchronize_session=False)
        )
        if won.rowcount != 1:
            continue
        await record_decision(
            db, org_id=org_id, kind=DecisionKind.HELD_RUN_RELEASE, target_type="analysis_job", target_id=job_id,
            outcome="approved", decided_via=DecidedVia.HUMAN, decided_by=user_id, reason="rows_released",
            evidence_refs=[{"type": "analysis_job", "id": job_id}],
            before={"status": JobStatus.AWAITING_REVIEW.value, "reasons": [ROWS_WAITING]},
            after={"status": JobStatus.COMPLETED.value},
        )
        done.append(job_id)
    return done
