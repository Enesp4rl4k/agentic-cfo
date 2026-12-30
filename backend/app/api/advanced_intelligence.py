"""
Advanced Intelligence API

POST /advanced/nl-simulate         -- NL sorgu → simulasyon
POST /advanced/proactive-scan      -- Manuel KRI tarama ve alert tetikleme
GET  /advanced/alert-history       -- Proaktif alert gecmisi
POST /advanced/board-deck-pdf      -- CEO board deck PDF export
POST /advanced/temporal/auto-record -- CFO analizini otomatik temporal kayit
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import load_owned_job, require_writer
from app.api.auth import get_current_user
from app.core import degraded
from app.core.http_headers import content_disposition
from app.database import get_db
from app.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)


def _get_org_id(user: User) -> str:
    org_id = getattr(user, "org_id", None) or getattr(user, "organization_id", None)
    if not org_id:
        raise HTTPException(status_code=400, detail="Hesabınız bir şirkete bağlı değil.")
    return str(org_id)


def _assemble_board_deck(
    dashboard: dict[str, Any],
    *,
    company_name: str,
    period: str,
    include_swot: bool = True,
    include_kri: bool = True,
) -> dict[str, Any]:
    """Build a BoardDeckPDFBuilder-shaped deck dict from a CFO dashboard JSON.

    Reuses the same deck assembly as the TR vertical — the dashboard JSON has
    the `pnl` / `forecast` / `anomalies` keys `_board_deck_from` reads. That one
    takes a CFO run's own figures (kuruş); the stored dashboard is lira.
    """
    from app.agents.tr_vertical import _board_deck_from
    from app.services.report_units import StoredCfoReport, stored_report_to_kurus

    deck = _board_deck_from(company_name, period, stored_report_to_kurus(StoredCfoReport(dashboard or {})), None)
    if include_swot and "swot" not in deck:
        deck["swot"] = (dashboard or {}).get("swot") or {}
    if not include_kri:
        deck.pop("kri_posture", None)
    return deck


# ── NL Simulation ──────────────────────────────────────────────────────────────

class NLSimulateRequest(BaseModel):
    query:   str = Field(..., description="Dogal dil simulasyon sorusu")
    job_id:  str | None = None
    context: dict[str, Any] | None = None


@router.post("/advanced/nl-simulate")
async def nl_simulate(
    req:          NLSimulateRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Dogal dil sorgusu → simulasyon motoru.

    Ornek sorgular:
    - "5 muhendis isse alırsam 12 ayda ne olur?"
    - "Nakit 3 ayda biterse ne olur?"
    - "Pazarlama butcesini 2 katina cikarsak?"
    - "Giderleri %20 azaltırsak?"

    Bridge sorguyu otomatik sınıflandirir, parametreleri cikarir,
    uygun simulasyon motorunu calistirir ve Turkce yanit dondurur.
    """
    from app.services.nl_simulation_bridge import get_nl_simulation_bridge

    org_id = _get_org_id(current_user)
    bridge = get_nl_simulation_bridge()

    try:
        result = await bridge.process(
            query   = req.query,
            org_id  = org_id,
            job_id  = req.job_id,
            context = req.context,
        )
        return {
            "ok":                  result.error is None,
            "simulation_type":     result.simulation_type,
            "intent_confidence":   result.intent_confidence,
            "extracted_params":    result.extracted_params,
            "answer":              result.answer,
            "simulation_result":   result.simulation_result,
            "follow_up_questions": result.follow_up_questions,
            "error":               result.error,
        }
    except Exception:
        logger.exception("NL simülasyon başarısız org=%s", org_id)
        raise HTTPException(
            status_code=500,
            detail="Senaryo simülasyonu tamamlanamadı. Lütfen biraz sonra yeniden deneyin.",
        )


# ── Proactive Alerts ────────────────────────────────────────────────────────────

@router.post("/advanced/proactive-scan", dependencies=[Depends(require_writer)])
async def proactive_scan(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Manuel KRI tarama ve alert tetikleme.
    Normalde scheduler calistirir; test ve debug icin manuel tetikleme.
    """
    from app.agents.orchestration.proactive_alerts import get_proactive_orchestrator

    org_id       = _get_org_id(current_user)
    orchestrator = get_proactive_orchestrator(db=db)

    try:
        result = await orchestrator.scan_and_alert(org_id=org_id)
        return {"data": {"org_id": org_id, **result}, "error": None}
    except Exception:
        logger.exception("Proaktif tarama başarısız org=%s", org_id)
        raise HTTPException(
            status_code=500,
            detail="Proaktif tarama tamamlanamadı. Lütfen biraz sonra yeniden deneyin.",
        )


@router.get("/advanced/alert-history")
async def get_alert_history(
    limit:        int = 20,
    severity:     str | None = None,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Son proaktif alertleri listele."""
    from sqlalchemy import text

    org_id = _get_org_id(current_user)

    try:
        query = """
            SELECT alert_id, trigger, severity, title, body,
                   channels, created_at, dispatched
            FROM proactive_alerts
            WHERE org_id = :org_id
        """
        params: dict[str, Any] = {"org_id": org_id}

        if severity:
            query += " AND severity = :severity"
            params["severity"] = severity

        # "Skipped: missing <inputs>" scan records are for the people who can fix the data.
        if str(getattr(current_user.role, "value", current_user.role)) not in ("owner", "admin"):
            query += " AND trigger != 'scan_skipped'"

        query += " ORDER BY created_at DESC LIMIT :limit"
        params["limit"] = limit

        result = await db.execute(text(query), params)
        rows   = result.fetchall()

        import json
        alerts = [
            {
                "alert_id":   row.alert_id,
                "trigger":    row.trigger,
                "severity":   row.severity,
                "title":      row.title,
                "body":       row.body[:200] + "..." if len(row.body or "") > 200 else row.body,
                "channels":   json.loads(row.channels) if row.channels else [],
                "created_at": row.created_at,
                "dispatched": row.dispatched,
            }
            for row in rows
        ]
        return {"data": {"alerts": alerts, "count": len(alerts)}, "error": None}

    except Exception as exc:
        # "The table does not exist yet" at DEBUG, with an empty list: a missing or broken table is a deployment
        # fault, and an empty history read as "no alert was ever raised".
        degraded.soft_fail("alerts.proactive_history", exc)
        raise HTTPException(status_code=503, detail="Uyarı geçmişi şu an okunamadı; lütfen tekrar deneyin.") from exc


# ── Board Deck PDF ─────────────────────────────────────────────────────────────

class BoardDeckPDFRequest(BaseModel):
    job_id:       str | None = None
    org_id_param: str | None = None
    company_name: str | None = None
    period:       str | None = None
    include_swot:     bool = True
    include_kri:      bool = True
    include_cascade:  bool = False


@router.post("/advanced/board-deck-pdf")
async def board_deck_pdf(
    req:          BoardDeckPDFRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """
    CEO board deck + SWOT + KRI + Cross-domain insights → PDF.

    Dosya tarayicida dogrudan indirilir.
    """
    org_id = _get_org_id(current_user)

    try:
        from app.api.reports_pdf import _load_dashboard_for_job
        from app.services.board_deck_pdf import BoardDeckPDFBuilder

        # A job id from the request body, loaded without asking whose it was.
        if req.job_id:
            await load_owned_job(db, req.job_id, current_user)
        dashboard = await _load_dashboard_for_job(req.job_id, db) if req.job_id else {}
        deck = _assemble_board_deck(
            dashboard,
            company_name=req.company_name or "Şirket",
            period=req.period or "",
            include_swot=req.include_swot,
            include_kri=req.include_kri,
        )
        pdf_bytes = await asyncio.to_thread(BoardDeckPDFBuilder().build_pdf, deck)
        filename = f"board-deck-{org_id[:8]}.pdf"
        return StreamingResponse(
            iter([pdf_bytes]),
            media_type = "application/pdf",
            headers    = {
                "Content-Disposition": content_disposition(f"{filename}"),
                "Content-Length":      str(len(pdf_bytes)),
            },
        )
    except HTTPException:
        raise
    except Exception:
        logger.exception("Yönetim kurulu sunumu PDF üretimi başarısız org=%s job=%s", org_id, req.job_id)
        raise HTTPException(
            status_code=500,
            detail="Yönetim kurulu sunumu PDF'i oluşturulamadı. Lütfen biraz sonra yeniden deneyin.",
        )


# ── Temporal Auto-record ──────────────────────────────────────────────────────

class TemporalAutoRecordRequest(BaseModel):
    agent:      str = Field(..., description="cfo|cto|cmo|chro|coo|risk")
    period:     str = Field(..., description="2024-12 veya 2024-Q4")
    job_id:     str | None = None
    data_source: str = "manual"


@router.post("/advanced/temporal/auto-record",
    dependencies=[Depends(require_writer)])
async def temporal_auto_record(
    req:          TemporalAutoRecordRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    CompanyContext'teki mevcut agent sonucunu temporal log'a otomatik kaydet.
    Her analiz sonrasinda cagirilmasi onerilir.
    """
    from app.services.company_context import get_company_context
    from app.services.runway_display import runway_for_display
    from app.services.tech_risk import SCALE_KEY, scale_of
    from app.services.temporal_intelligence import get_temporal_engine

    org_id = _get_org_id(current_user)

    try:
        ctx   = await get_company_context(org_id, db)
        cfo_r = getattr(ctx, f"last_{req.agent}_result", None) or {}

        # Agent bazinda metrik cikarimi
        metrics: dict[str, Any] = {}
        if req.agent == "cfo" and cfo_r:
            pnl      = cfo_r.get("pnl") or {}
            cashflow = cfo_r.get("cashflow") or {}
            forecast = cfo_r.get("forecast") or {}
            runway   = runway_for_display(forecast)
            # Money stays as the stored report states it: lira.
            metrics  = {
                "revenue":       pnl.get("revenue"),
                "net_margin":    pnl.get("net_margin"),
                "gross_margin":  pnl.get("gross_margin"),
                "runway_months": runway.months if runway.proven else None,
                "net_change":    cashflow.get("net_change"),
            }
            # A figure the analysis did not compute is not recorded as a measurement (no 0 in the history).
            metrics = {k: v for k, v in metrics.items() if v is not None}
        else:
            # The figures of an agent are in its summary; the numbers beside it (`min_confidence`) measure the run.
            summary = cfo_r.get(f"{req.agent}_summary") or {}
            metrics = {k: v for k, v in summary.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}

        if not metrics:
            return {"ok": False, "reason": f"{req.agent} icin metrik bulunamadi"}
        recorded = len(metrics)
        if req.agent == "cto" and (scale := scale_of(cfo_r.get("cto_summary"))):
            metrics[SCALE_KEY] = scale   # a score is compared later only when its record says which scale it is on

        engine = get_temporal_engine(db=db)
        event  = await engine.record_analysis_async(
            org_id      = org_id,
            agent       = req.agent,
            period      = req.period,
            metrics     = metrics,
            confidence  = 0.85,
            data_source = req.data_source,
        )
        return {"ok": True, "event_id": event.event_id, "metrics_recorded": recorded}

    except Exception:
        logger.exception("Otomatik analiz kaydı başarısız org=%s", org_id)
        raise HTTPException(
            status_code=500,
            detail="Analiz kaydı eklenemedi. Lütfen biraz sonra yeniden deneyin.",
        )
