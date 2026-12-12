"""
Alert Digest API — Phase 5.2

GET  /api/v1/alerts/digest/{job_id}
     Daily alert digest: critical + high + aggregated groups + suppressed count.
     Runs all job alerts through the SmartAlertRouter before returning.

GET  /api/v1/alerts/digest/latest
     Latest digest across all recent jobs (last 24h).

POST /api/v1/alerts/acknowledge/{job_id}/{alert_hash}
     Mark an alert as acknowledged (stored in Redis; 503 if it was not stored).
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import owned_job, require_writer
from app.api.auth import get_current_user
from app.database import get_db
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.report import Report, ReportFormat
from app.models.user import User
from app.services.alert_router import AlertRouter, RawAlert
from app.services.company_runway import company_runway
from app.services.runway import runway_alert, runway_line
from app.services.runway_display import runway_for_display

router = APIRouter()
logger = logging.getLogger(__name__)

_alert_router = AlertRouter(
    dedup_ttl_hours=4,
    aggregation_threshold=3,
    escalate_threshold=0.75,
)


def _extract_raw_alerts(job: AnalysisJob, dashboard_data: dict[str, Any]) -> list[RawAlert]:
    """
    Extract RawAlert objects from a completed analysis job's dashboard JSON.
    Combines: cashflow alerts, forecast alerts, anomaly narratives, triggered_alerts.
    """
    raw: list[RawAlert] = []
    job_id = job.id
    ts = job.completed_at or job.updated_at or datetime.now(UTC)

    # ── CFO pipeline alerts ────────────────────────────────────────────────
    cashflow = dashboard_data.get("cashflow") or {}
    for a in cashflow.get("alerts") or []:
        raw.append(RawAlert(
            level=a.get("level", "warning"),
            message=a.get("message", ""),
            domain="cfo",
            source="cashflow",
            job_id=job_id,
            timestamp=ts,
        ))

    forecast = dashboard_data.get("forecast") or {}
    for a in forecast.get("alerts") or []:
        # The runway of ONE file's own months is not the company's: the company's runway is
        # read from the ledger (`_company_runway`), the way the radar and the briefing read it.
        if a.get("basis") == "runway":
            continue
        raw.append(RawAlert(
            level=a.get("level", "warning"),
            message=a.get("message", ""),
            domain="cfo",
            source="forecast",
            job_id=job_id,
            timestamp=ts,
        ))

    # Monte Carlo runway risk alert
    # Only a risk counted from a proven balance, with growth estimated from the company's own
    # months, says anything (a figure counted from zero, or from stand-in defaults, does not):
    # and a share of simulations is a model's statement, a warning at most.
    mc = forecast.get("monte_carlo") or {}
    risk = mc.get("runway_risk_pct")
    if (
        isinstance(risk, int | float)
        and risk > 30
        and mc.get("runway_risk_basis") == "opening_cash"
        and mc.get("growth_basis") == "gecmis_aylar"
    ):
        raw.append(RawAlert(
            level="warning",
            # The share of simulations that go negative, said as that. It read
            # "%X olasılıkla ... yaşanabilir", which states a probability the
            # simulation does not produce on its own.
            message=(
                f"Simülasyonların %{mc['runway_risk_pct']:.0f}'inde ilk 6 ayda "
                f"kümülatif nakit negatife düşüyor."
            ),
            domain="cfo",
            source="monte_carlo",
            job_id=job_id,
            timestamp=ts,
            evidence={"runway_risk_pct": mc["runway_risk_pct"],
                      "n_simulations": mc.get("n_simulations"),
                      "growth_basis": mc.get("growth_basis")},
        ))

    # ── Job-level triggered alerts ─────────────────────────────────────────
    for a in job.logs or []:
        if not a.get("ok") and a.get("detail"):
            raw.append(RawAlert(
                level="warning",
                message=f"Agent '{a.get('step')}' hatası: {a.get('detail')}",
                domain="cfo",
                source=a.get("step", "pipeline"),
                job_id=job_id,
                timestamp=ts,
            ))

    return raw


async def _company_runway(
    db: AsyncSession, org_id: str | None, job_id: str,
) -> tuple[dict[str, Any] | None, RawAlert | None]:
    """The company's runway block (the radar's own: `company_runway`) and the alert it says, if any."""
    if not org_id:
        return None, None
    block = await company_runway(db, org_id)
    said = runway_alert(block)
    alert = RawAlert(
        level=said["level"], message=said["message"], domain="cfo", source="runway",
        job_id=job_id, org_id=org_id,
    ) if said else None
    return block, alert


def _runway_summary(block: dict[str, Any] | None) -> dict[str, Any] | None:
    """What a page needs of the company's runway: the status, the months, the sentence and its balance."""
    if block is None:
        return None
    # Months through the one reader (value and basis), not the bare block field: the block stands behind its own figure.
    view = runway_for_display({"runway": block, "scenarios": {"base": block}})
    return {
        "status": block["status"],
        "runway_months": view.months,
        "level": block.get("level"),
        "line": runway_line(block),
        "message": block["message"],
        "opening_cash_cents": block.get("opening_cash_cents"),
        "as_of": block.get("as_of"),
        "currency": block.get("currency"),
    }


def _build_digest_response(
    job_id: str,
    raw_alerts: list[RawAlert],
    period: str = "son analiz",
) -> dict[str, Any]:
    """Run alerts through router and return structured digest."""
    decisions = _alert_router.process_alerts(raw_alerts, recent_history=[])
    digest = _alert_router.build_digest(decisions)

    return {
        "job_id":   job_id,
        "period":   period,
        "generated_at": datetime.now(UTC).isoformat(),
        "summary": (
            f"{len(digest['critical'])} kritik, "
            f"{len(digest['high'])} yüksek, "
            f"{digest['suppressed_count']} tekrar bastırıldı"
        ),
        **digest,
    }


@router.get("/alerts/digest/{job_id}")
async def get_alert_digest(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    job: AnalysisJob = Depends(owned_job),
) -> dict[str, Any]:
    """
    Smart alert digest for a specific analysis job.

    Runs all job alerts through the AlertRouter (dedup + aggregation + routing)
    and returns a structured digest — critical, high, aggregated, suppressed count.

    Use this instead of raw alert arrays to avoid alert fatigue.
    """
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")

    if job.status not in (JobStatus.COMPLETED, JobStatus.AWAITING_REVIEW):
        raise HTTPException(
            status_code=409,
            detail="Özet yalnızca tamamlanmış analizler için hazırlanır; bu analiz henüz tamamlanmadı.",
        )

    # Load dashboard JSON
    result = await db.execute(
        select(Report)
        .where(Report.job_id == job_id, Report.report_format == ReportFormat.JSON)
        .order_by(desc(Report.created_at))
        .limit(1)
    )
    report = result.scalar_one_or_none()
    dashboard_data = report.data if report else {}

    raw_alerts = _extract_raw_alerts(job, dashboard_data)
    _, company_alert = await _company_runway(db, job.org_id, job_id)
    if company_alert is not None:
        raw_alerts.append(company_alert)
    digest = _build_digest_response(
        job_id=job_id,
        raw_alerts=raw_alerts,
        period=job.completed_at.strftime("%d %b %Y %H:%M") if job.completed_at else "son analiz",
    )

    return {"data": digest, "error": None}


@router.get("/alerts/digest/latest")
async def get_latest_digest(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    hours: int = 24,
) -> dict[str, Any]:
    """
    Aggregate alert digest across all jobs completed in the last N hours.

    Useful for a daily morning briefing: "What happened overnight?"
    """
    since = datetime.now(UTC) - timedelta(hours=hours)

    q = (
        select(AnalysisJob)
        .where(
            AnalysisJob.status == JobStatus.COMPLETED,
            AnalysisJob.completed_at >= since,
        )
        .order_by(desc(AnalysisJob.completed_at))
        .limit(20)
    )
    # Scope to org
    if current_user.org_id:
        q = q.where(AnalysisJob.org_id == current_user.org_id)

    result = await db.execute(q)
    jobs = result.scalars().all()

    if not jobs:
        return {
            "data": {
                "period": f"Son {hours} saat",
                "generated_at": datetime.now(UTC).isoformat(),
                "summary": "Bu dönemde tamamlanan analiz yok.",
                "critical": [],
                "high": [],
                "aggregated": [],
                "suppressed_count": 0,
                "total_actionable": 0,
                "top_action": "Analiz verisi yok.",
            },
            "error": None,
        }

    # Batch-fetch all reports in a single query (resolving N+1 anti-pattern)
    job_ids = [j.id for j in jobs]
    report_result = await db.execute(
        select(Report)
        .where(Report.job_id.in_(job_ids), Report.report_format == ReportFormat.JSON)
        .order_by(desc(Report.created_at))
    )
    all_reports = report_result.scalars().all()
    reports_by_job: dict[str, Any] = {}
    for rep in all_reports:
        if rep.job_id not in reports_by_job:
            reports_by_job[rep.job_id] = rep.data or {}

    all_raw: list[RawAlert] = []
    for job in jobs:
        dashboard_data = reports_by_job.get(job.id, {})
        all_raw.extend(_extract_raw_alerts(job, dashboard_data))

    # Route with dedup — alerts from same domain/message in different jobs are deduped
    decisions = _alert_router.process_alerts(all_raw, recent_history=[])
    digest = _alert_router.build_digest(decisions)

    return {
        "data": {
            "period": f"Son {hours} saat",
            "job_count": len(jobs),
            "generated_at": datetime.now(UTC).isoformat(),
            "summary": (
                f"{len(jobs)} analiz tamamlandı — "
                f"{len(digest['critical'])} kritik, "
                f"{len(digest['high'])} yüksek, "
                f"{digest['suppressed_count']} tekrar bastırıldı"
            ),
            **digest,
        },
        "error": None,
    }


@router.get("/alerts/top/{job_id}")
async def get_top_alerts(
    job_id: str,
    limit: int = 3,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    job: AnalysisJob = Depends(owned_job),
) -> dict[str, Any]:
    """
    Return the top N most actionable alerts for a job — prioritized for the
    "What should I do now?" ActionBar widget on the dashboard.

    Scoring:
      - critical > high > warning > info (40/30/20/10 base points)
      - Source bonus: anomaly +15, cashflow +10, forecast +5
      - Monte Carlo runway risk bonus: up to +20
    """
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")

    result = await db.execute(
        select(Report)
        .where(Report.job_id == job_id, Report.report_format == ReportFormat.JSON)
        .order_by(desc(Report.created_at))
        .limit(1)
    )
    report = result.scalar_one_or_none()
    dashboard_data = report.data if report else {}

    raw_alerts = _extract_raw_alerts(job, dashboard_data)
    block, company_alert = await _company_runway(db, job.org_id, job_id)
    if company_alert is not None:
        raw_alerts.append(company_alert)
    runway = _runway_summary(block)
    if not raw_alerts:
        return {"data": {"top_alerts": [], "total_raw": 0, "company_runway": runway}, "error": None}

    # Score each raw alert
    _LEVEL_SCORE = {"critical": 40, "error": 35, "warning": 20, "info": 10}
    _SOURCE_BONUS = {"anomaly": 15, "cashflow": 10, "forecast": 8, "monte_carlo": 20, "runway": 25}

    scored: list[dict[str, Any]] = []
    for alert in raw_alerts:
        score = _LEVEL_SCORE.get(alert.level, 10)
        score += _SOURCE_BONUS.get(alert.source, 0)
        scored.append({
            "level": alert.level,
            "message": alert.message,
            "source": alert.source,
            "domain": alert.domain,
            "score": score,
            "action": _suggest_action(alert),
        })

    # Sort by score descending, take top N
    scored.sort(key=lambda x: -x["score"])
    top = scored[:limit]

    return {
        "data": {
            "top_alerts": top,
            "total_raw": len(raw_alerts),
            "has_critical": any(a["level"] == "critical" for a in top),
            # The company's runway as the radar says it (one source), whatever file this page is about.
            "company_runway": runway,
        },
        "error": None,
    }


def _suggest_action(alert: RawAlert) -> str:
    """Generate a short actionable suggestion for an alert."""
    source = alert.source
    level = alert.level
    if source == "runway":
        return "Nakit Radarı sayfasında kasa ve haftalık beklentiyi inceleyin."
    if source == "cashflow" and level == "critical":
        return "Nakit çıkışlarını inceleyin ve giderleri önceliklendirin."
    if source == "cashflow":
        return "Nakit akışı sayfasını inceleyin."
    if source == "forecast":
        return "Tahmin senaryolarını gözden geçirin."
    if source == "anomaly":
        return "Anomaliler sayfasında işlemi doğrulayın."
    if source == "monte_carlo":
        return "Nakit ömrü riskini değerlendirin, bütçeyi gözden geçirin."
    if level == "critical":
        return "Acil müdahale gerekiyor — ilgili sayfayı inceleyin."
    return "Detaylar için analiz sayfasını inceleyin."


@router.post("/alerts/acknowledge/{job_id}/{alert_fingerprint}",
    dependencies=[Depends(require_writer)])
async def acknowledge_alert(
    job_id: str,
    alert_fingerprint: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    job: AnalysisJob = Depends(owned_job),
) -> dict[str, Any]:
    """
    Mark an alert as acknowledged.
    The fingerprint comes from RawAlert.fingerprint (12-char hex).

    Stores the acknowledgement in Redis with a 24h TTL. If it could not be stored the
    answer is 503: a person must not be told it is done when
    it is not.
    """
    try:
        import json

        from app.worker import get_arq_pool

        pool = await get_arq_pool()
        ack_key = f"ack:{job_id}:{alert_fingerprint}"
        await pool.set(
            ack_key,
            json.dumps({
                "job_id": job_id,
                "fingerprint": alert_fingerprint,
                "acknowledged_at": datetime.now(UTC).isoformat(),
            }),
            ex=86400,  # 24h
        )
    except Exception as exc:
        logger.warning("Could not store acknowledgement in Redis: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Onay kaydedilemedi; uyarı onaylanmış sayılmadı. Biraz sonra yeniden deneyin.",
        ) from exc

    return {
        "data": {
            "job_id": job_id,
            "fingerprint": alert_fingerprint,
            "acknowledged": True,
            "stored_in_redis": True,
        },
        "error": None,
    }
