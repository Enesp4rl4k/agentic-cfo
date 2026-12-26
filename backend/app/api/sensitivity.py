"""
Sensitivity Analysis API — What-If endpoints.

POST /api/v1/analysis/{job_id}/sensitivity/matrix
    2D sensitivity matrix: two variables × their ranges → net_income grid

POST /api/v1/analysis/{job_id}/sensitivity/variable
    1D sensitivity: single variable → list of outcomes

GET  /api/v1/analysis/{job_id}/sensitivity/variables
    List available variables and their default ranges
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.sensitivity_agent import baseline
from app.api.access import owned_job
from app.api.auth import get_current_user
from app.database import get_db
from app.models.analysis_job import AnalysisJob
from app.models.report import Report, ReportFormat
from app.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)


class SensitivityMatrixRequest(BaseModel):
    row_variable: str = Field(
        default="headcount_change_pct",
        description="Row axis variable (see GET /variables for options)",
    )
    col_variable: str = Field(
        default="pricing_change_pct",
        description="Column axis variable",
    )
    row_range: list[float] | None = Field(
        default=None,
        description="Custom % values for row axis. If None, uses default range.",
    )
    col_range: list[float] | None = Field(
        default=None,
        description="Custom % values for col axis.",
    )


class SensitivityVariableRequest(BaseModel):
    variable: str = Field(
        default="headcount_change_pct",
        description="Variable to analyze",
    )
    change_range: list[float] | None = Field(
        default=None,
        description="Custom % change values. If None, uses default range.",
    )


async def _get_pnl_for_job(job_id: str, db: AsyncSession) -> dict[str, Any]:
    """Fetch the most recent P&L JSON for a job from the reports table."""
    result = await db.execute(
        select(Report)
        .where(
            Report.job_id == job_id,
            Report.report_format == ReportFormat.JSON,
        )
        .order_by(Report.created_at.desc())
        .limit(1)
    )
    report = result.scalar_one_or_none()
    if not report or not report.data:
        raise HTTPException(
            status_code=404,
            detail=(
                "Bu analiz için kâr/zarar verisi bulunamadı. Önce mali analizi çalıştırın."
            ),
        )
    pnl = report.data.get("pnl")
    if not pnl or pnl.get("computed") is False:
        raise HTTPException(
            status_code=422,
            detail="Analiz raporunda kâr/zarar verisi eksik.",
        )
    # A figure the report never computed is null: leave it out, the engine treats an absent key as its own default
    # instead of doing arithmetic on None. The figures it starts from have no default: without them there is no answer.
    base = baseline({k: v for k, v in pnl.items() if v is not None})
    if base is None:
        raise HTTPException(
            status_code=422,
            detail="Analiz raporunda kâr/zarar verisi eksik.",
        )
    return base


@router.get("/analysis/{job_id}/sensitivity/variables")
async def list_sensitivity_variables(
    job_id: str,
    current_user: User = Depends(get_current_user),
    job: AnalysisJob = Depends(owned_job),
) -> dict[str, Any]:
    """List all available sensitivity variables and their default ranges."""
    from app.agents.sensitivity_agent import DEFAULT_RANGES, VARIABLE_LABELS
    return {
        "data": {
            "variables": [
                {
                    "key": key,
                    "label": VARIABLE_LABELS.get(key, key),
                    "default_range": rng,
                    "unit": "%",
                }
                for key, rng in DEFAULT_RANGES.items()
            ]
        },
        "error": None,
    }


@router.post("/analysis/{job_id}/sensitivity/matrix")
async def compute_sensitivity_matrix(
    job_id: str,
    body: SensitivityMatrixRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    job: AnalysisJob = Depends(owned_job),
) -> dict[str, Any]:
    """
    Compute a 2D sensitivity matrix.

    Returns a grid of net_income values showing how the outcome changes
    as two variables vary simultaneously.

    Example: row=headcount (-30% to +30%), col=pricing (-20% to +20%)
    → 7x7 matrix of net_income outcomes + best/worst case analysis.

    The matrix is ready for heatmap rendering on the frontend.
    """
    from app.agents.sensitivity_agent import (
        DEFAULT_RANGES,
        compute_sensitivity_matrix,
    )

    # Validate variables
    if body.row_variable not in DEFAULT_RANGES:
        raise HTTPException(
            status_code=400,
            detail=f"Bilinmeyen satır değişkeni: '{body.row_variable}'. Geçerli değişkenler: {', '.join(DEFAULT_RANGES)}",
        )
    if body.col_variable not in DEFAULT_RANGES:
        raise HTTPException(
            status_code=400,
            detail=f"Bilinmeyen sütun değişkeni: '{body.col_variable}'. Geçerli değişkenler: {', '.join(DEFAULT_RANGES)}",
        )
    if body.row_variable == body.col_variable:
        raise HTTPException(
            status_code=400,
            detail="Satır ve sütun değişkenleri farklı olmalıdır.",
        )

    pnl = await _get_pnl_for_job(job_id, db)

    try:
        result = compute_sensitivity_matrix(
            pnl=pnl,
            row_variable=body.row_variable,
            col_variable=body.col_variable,
            row_range=body.row_range,
            col_range=body.col_range,
        )
    except Exception:
        logger.exception("Sensitivity matrix failed for job=%s", job_id)
        raise HTTPException(status_code=500, detail="Duyarlılık analizi tamamlanamadı. Lütfen biraz sonra yeniden deneyin.")

    return {"data": result, "error": None}


@router.post("/analysis/{job_id}/sensitivity/variable")
async def compute_single_sensitivity(
    job_id: str,
    body: SensitivityVariableRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    job: AnalysisJob = Depends(owned_job),
) -> dict[str, Any]:
    """
    1D sensitivity analysis for a single variable.

    Shows how net_income changes as one variable changes across its range.
    Also identifies the breakeven threshold (where net_income = 0).

    Example: variable=headcount_change_pct
    → List of outcomes for each headcount change from -30% to +30%
    """
    from app.agents.sensitivity_agent import (
        DEFAULT_RANGES,
        compute_single_variable_sensitivity,
    )

    if body.variable not in DEFAULT_RANGES:
        raise HTTPException(
            status_code=400,
            detail=f"Bilinmeyen değişken: '{body.variable}'. Geçerli değişkenler: {', '.join(DEFAULT_RANGES)}",
        )

    pnl = await _get_pnl_for_job(job_id, db)

    try:
        result = compute_single_variable_sensitivity(
            pnl=pnl,
            variable=body.variable,
            change_range=body.change_range,
        )
    except Exception:
        logger.exception("Single sensitivity failed for job=%s", job_id)
        raise HTTPException(status_code=500, detail="Duyarlılık analizi tamamlanamadı. Lütfen biraz sonra yeniden deneyin.")

    return {"data": result, "error": None}
