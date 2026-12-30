"""
Multi-Period Comparison API — DQ-4

POST /comparison/multi-period
    Compare 2-3 analysis jobs side by side.
    Returns revenue, margin, cash flow, OpEx trends + change indicators.

GET  /comparison/jobs
    List the user's completed analysis jobs (for selecting periods).
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import can_access
from app.api.auth import get_current_user
from app.database import get_db
from app.models.analysis_job import AnalysisJob
from app.models.report import Report, ReportFormat
from app.models.user import User
from app.services.multi_period_comparison import (
    MultiPeriodComparisonEngine,
    _extract_period_data,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["comparison"])


class MultiPeriodRequest(BaseModel):
    job_ids: list[str]

    @field_validator("job_ids")
    @classmethod
    def validate_job_count(cls, v: list[str]) -> list[str]:
        if len(v) < 2:
            raise ValueError("En az 2 job_id gereklidir.")
        if len(v) > 3:
            raise ValueError("En fazla 3 dönem karşılaştırılabilir.")
        return v


@router.post("/comparison/multi-period")
async def multi_period_comparison(
    body: MultiPeriodRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Compare 2-3 completed analysis jobs.
    Returns period metrics, change indicators, trend series and narrative.
    """
    # Load jobs — only the caller's. Every id in the body used to be loaded,
    # so comparing your own period against another company's was one request.
    result = await db.execute(
        select(AnalysisJob).where(AnalysisJob.id.in_(body.job_ids))
    )
    jobs = [j for j in result.scalars().all() if can_access(user, org_id=j.org_id, user_id=j.user_id)]

    if len(jobs) < 2:
        raise HTTPException(
            status_code=404,
            detail=f"İstenen {len(body.job_ids)} analizden yalnızca {len(jobs)} tanesi bulundu."
        )

    # Each period's figures are in its stored report; the job row holds only what the upload said about the file.
    rows = await db.execute(
        select(Report.job_id, Report.data)
        .where(Report.job_id.in_([j.id for j in jobs]), Report.report_format == ReportFormat.JSON)
        .order_by(Report.created_at)
    )
    reports: dict[str, dict[str, Any]] = {str(job_id): data for job_id, data in rows.all() if data}

    period_data_list = []
    for job in jobs:
        if str(job.id) not in reports:
            continue   # no report: nothing to compare, not a period of zeros
        try:
            period = _extract_period_data(str(job.id), reports[str(job.id)])
            period_data_list.append(period)
        except Exception as e:
            logger.warning("Failed to extract period data from job %s: %s", job.id, e)

    if len(period_data_list) < 2:
        raise HTTPException(
            status_code=422,
            detail="Analiz sonuçları çıkarılamadı. Analizlerin tamamlanmış olduğundan emin olun."
        )

    currencies = sorted({p.currency for p in period_data_list if p.currency})
    if len(currencies) > 1:
        raise HTTPException(
            status_code=422,
            detail=f"Dönemler farklı para birimlerinde ({', '.join(currencies)}); karşılaştırılamaz.",
        )

    # Run comparison
    try:
        engine = MultiPeriodComparisonEngine()
        report = engine.compare(period_data_list)
    except Exception:
        logger.exception("Dönem karşılaştırması başarısız org=%s", user.org_id)
        raise HTTPException(
            status_code=500,
            detail="Dönem karşılaştırması tamamlanamadı. Lütfen biraz sonra yeniden deneyin.",
        )

    return {"data": report.to_dict(), "error": None}


@router.get("/comparison/jobs")
async def list_completed_jobs(
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    List completed analysis jobs for the current user/org.
    Used by the comparison UI to let users pick periods.
    """
    org_id = str(user.org_id) if user.org_id else None

    query = (
        select(AnalysisJob)
        .where(AnalysisJob.status == "completed")
        .order_by(AnalysisJob.created_at.desc())
        .limit(limit)
    )

    if org_id:
        query = query.where(AnalysisJob.org_id == org_id)
    else:
        query = query.where(AnalysisJob.user_id == str(user.id))

    result = await db.execute(query)
    jobs = result.scalars().all()

    job_list = []
    for job in jobs:
        meta = job.result_metadata or {}
        pnl = meta.get("pnl") or {}
        job_list.append({
            "job_id": str(job.id),
            "filename": job.filename,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "status": job.status,
            "period_label": meta.get("period_label") or pnl.get("period") or str(job.id)[:8],
            "revenue": pnl.get("revenue"),
            "date_from": meta.get("date_from") or pnl.get("period_start"),
            "date_to": meta.get("date_to") or pnl.get("period_end"),
        })

    return {"data": {"jobs": job_list, "total": len(job_list)}, "error": None}
