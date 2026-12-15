import asyncio
import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import load_owned_job, owned_job
from app.api.auth import get_current_user
from app.core.clock import business_today
from app.core.http_headers import content_disposition
from app.core.timeutil import as_utc
from app.database import get_db
from app.models.analysis_job import AnalysisJob
from app.models.report import Report, ReportFormat
from app.models.user import User
from app.services.pdf import PDFRenderError

router = APIRouter()
logger = logging.getLogger(__name__)


# NOTE: Download route MUST be registered before the list route.
# FastAPI matches routes in registration order — "/reports/{id}/download"
# must come before "/reports/{id}" or it will never be reached.

@router.get("/reports/{report_id}/download")
async def download_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    """Download a generated Excel or PDF report file."""
    report = await db.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
    # A report is its job's: took no user at all before, so any report id
    # downloaded any organisation's workbook.
    await load_owned_job(db, report.job_id, current_user)
    if not report.file_path or not os.path.exists(report.file_path):
        raise HTTPException(status_code=404, detail="Rapor dosyası artık mevcut değil. Raporu yeniden oluşturun.")

    media_types: dict[str, str] = {
        ReportFormat.EXCEL.value: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ReportFormat.PDF.value: "application/pdf",
    }
    media_type = media_types.get(str(report.report_format), "application/octet-stream")
    filename = f"financial_report_{report.job_id}.{report.report_format}"

    return FileResponse(
        path=report.file_path,
        media_type=media_type,
        filename=filename,
    )


@router.get("/reports/{job_id}")
async def list_reports(
    job_id: str,
    job: AnalysisJob = Depends(owned_job),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all generated reports for a job."""
    result = await db.execute(
        select(Report).where(Report.job_id == job_id)
    )
    reports = result.scalars().all()
    return {
        "data": [
            {
                "id": r.id,
                "job_id": r.job_id,
                "report_type": r.report_type,
                "report_format": r.report_format,
                "has_file": bool(r.file_path and os.path.exists(r.file_path)),
                "created_at": as_utc(r.created_at).isoformat(),   # an instant with its offset: SQLite hands back a naive UTC value
            }
            for r in reports
        ],
        "error": None,
    }


@router.get(
    "/reports/{job_id}/executive-pdf",
    responses={
        404: {"description": "The job has no analysis data yet."},
        500: {"description": "The report could not be produced."},
        503: {"description": "No PDF engine on this server (error_code pdf_engine_unavailable)."},
    },
)
async def download_executive_report(
    job_id: str,
    company_name: str = Query(default="Şirket", description="Rapor başlığındaki şirket adı"),
    period: str | None = Query(default=None, description="Dönem etiketi, örn. '2024-Q1'"),
    job: AnalysisJob = Depends(owned_job),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """
    Generate and download a board-ready executive report PDF.

    Creates a professional single-page A4 PDF with:
    - KPI özet strip (ciro, brüt kâr, FAVÖK, net kâr, nakit)
    - CFO narrative
    - Aylık nakit akışı tablosu
    - Faaliyet giderleri dökümü
    - 12 aylık tahmin senaryoları
    - Uyarı özeti

    Suitable for direct use in management board presentations.
    """
    from app.models.report import ReportFormat

    # Load dashboard JSON
    result = await db.execute(
        select(Report)
        .where(Report.job_id == job_id, Report.report_format == ReportFormat.JSON)
        .order_by(desc(Report.created_at))
        .limit(1)
    )
    report = result.scalar_one_or_none()
    if not report or not report.data:
        raise HTTPException(
            status_code=404,
            detail="Bu analiz için veri bulunamadı. Önce analizi çalıştırın.",
        )

    try:
        from app.services.company_runway import company_runway
        from app.services.executive_report_pdf import generate_executive_report

        # The company's runway as the radar measures it today; the report's own figure is said beside it, dated.
        live_runway = await company_runway(db, str(job.org_id)) if job.org_id else None
        pdf_bytes = await asyncio.to_thread(
            generate_executive_report,
            dashboard=report.data,
            company_name=company_name,
            period=period,
            live_runway=live_runway,
        )
    except PDFRenderError:
        raise  # → 503 pdf_engine_unavailable (app.main handler)
    except RuntimeError as exc:
        logger.exception("Executive PDF failed for job=%s: %s", job_id, exc)
        raise HTTPException(status_code=500, detail="Yönetici raporu üretilemedi.") from exc

    safe_name = company_name.lower().replace(" ", "-").replace(".", "")[:30]
    filename  = f"{safe_name}-yonetim-raporu.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition(f"{filename}"),
            "Content-Length": str(len(pdf_bytes)),
        },
    )


# ── Unified Executive Report ──────────────────────────────────────────────────

@router.get("/reports/unified/summary")
async def get_unified_report_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Get a structured unified executive report (JSON) from CompanyContext.

    Combines all available C-Suite agent results:
    CFO + CTO + CMO + COO + CHRO + Risk + CEO synthesis.

    Returns a structured report with per-agent sections and executive summary.
    """
    from app.services.company_context import get_company_context
    from app.services.unified_report import build_unified_report

    org_id = str(user.org_id) if user.org_id else "default"
    ctx = await get_company_context(org_id, db)

    if not any([
        ctx.last_cfo_result, ctx.last_cto_result, ctx.last_cmo_result,
        ctx.last_coo_result, ctx.last_chro_result, ctx.last_risk_result,
        ctx.last_ceo_result,
    ]):
        raise HTTPException(
            status_code=404,
            detail="Henüz tamamlanmış analiz yok. Önce bir veya daha fazla agent analizi çalıştırın.",
        )

    from app.services.company_runway import company_runway

    report = build_unified_report(
        ctx_data=ctx.to_dict(),
        company_name=ctx.company_name,
        reporting_period=ctx.reporting_period,
        live_runway=await company_runway(db, org_id) if user.org_id else None,
    )

    return {"data": report, "error": None}


@router.get("/reports/unified/pdf")
async def download_unified_pdf(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """
    Download a unified executive board PDF from CompanyContext.

    Generates a multi-section A4 PDF covering all analyzed domains.
    Requires at least one completed agent analysis.
    """
    from app.services.company_context import get_company_context
    from app.services.unified_report import generate_unified_pdf

    org_id = str(user.org_id) if user.org_id else "default"
    ctx = await get_company_context(org_id, db)

    if not ctx.last_cfo_result and not ctx.last_ceo_result:
        raise HTTPException(
            status_code=404,
            detail="En az bir CFO veya CEO analizi tamamlanmış olmalı.",
        )

    from app.services.company_runway import company_runway

    live_runway = await company_runway(db, org_id) if user.org_id else None
    try:
        pdf_bytes = await asyncio.to_thread(
            generate_unified_pdf,
            ctx_data=ctx.to_dict(),
            company_name=ctx.company_name,
            reporting_period=ctx.reporting_period,
            live_runway=live_runway,
        )
    except RuntimeError:
        logger.exception("Birleşik PDF üretilemedi (çalışma ortamı) org=%s", org_id)
        raise HTTPException(
            status_code=500,
            detail="PDF şu anda oluşturulamıyor. Sorun bizde; destek ekibine bildirin.",
        )
    except Exception:
        logger.exception("Unified PDF generation failed for org=%s", org_id)
        raise HTTPException(
            status_code=500,
            detail="PDF üretimi tamamlanamadı. Lütfen biraz sonra yeniden deneyin.",
        )

    company = (ctx.company_name or "sirket").lower().replace(" ", "-")[:25]
    date_str = business_today().strftime("%Y%m%d")
    filename = f"{company}-yonetim-raporu-{date_str}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition(f"{filename}"),
            "Content-Length": str(len(pdf_bytes)),
        },
    )
