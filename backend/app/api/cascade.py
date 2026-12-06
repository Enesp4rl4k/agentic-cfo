"""
Cascade Risk Simulator API

POST /cascade/simulate  — Zincirleme risk simülasyonu
GET  /cascade/triggers  — Desteklenen tetikleyici listesi

Tetikleyici türleri:
  cash_crisis         → runway_months
  revenue_drop        → drop_pct
  key_person_loss     → role
  market_shock        → usd_try_increase_pct, inflation_pct
"""
from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import current_user_org_matches, load_owned_job
from app.api.auth import get_current_user
from app.database import get_db
from app.models.user import User

router = APIRouter()
logger = logging.getLogger(__name__)


# ── Request şemaları ──────────────────────────────────────────────────────────

class CashCrisisParams(BaseModel):
    runway_months: float = Field(..., gt=0, le=60, description="Kalan nakit ömrü (ay)")


class RevenueDropParams(BaseModel):
    drop_pct: float = Field(..., gt=0, le=1.0, description="Gelir düşüş oranı (0.0–1.0)")


class KeyPersonLossParams(BaseModel):
    role: Literal["cto", "cfo", "ceo", "cmo", "chro"] = Field(
        ..., description="Ayrılan kişinin rolü"
    )


class MarketShockParams(BaseModel):
    usd_try_increase_pct: float = Field(30.0, ge=0, le=500, description="USD/TRY artış yüzdesi")
    inflation_pct: float = Field(50.0, ge=0, le=200, description="Yıllık enflasyon yüzdesi")


class CascadeSimulateRequest(BaseModel):
    """Cascade simülasyon isteği."""
    trigger: Literal[
        "cash_crisis",
        "revenue_drop",
        "key_person_loss",
        "market_shock",
    ] = Field(..., description="Tetikleyici olay tipi")

    # Bağlam kaynağı — biri sağlanmalı
    job_id: str | None = Field(None, description="CFO analiz job_id'si (şirket verisi için)")
    org_id: str | None = Field(None, description="Org ID (CompanyContext'ten veri çek)")

    # Tetikleyiciye özel parametreler
    cash_crisis:      CashCrisisParams     | None = None
    revenue_drop:     RevenueDropParams    | None = None
    key_person_loss:  KeyPersonLossParams  | None = None
    market_shock:     MarketShockParams    | None = None


# ── Helpers ────────────────────────────────────────────────────────────────────

async def _load_context_from_job(
    job_id: str,
    db: AsyncSession,
) -> dict[str, Any]:
    """Job ID'den P&L, cashflow, forecast verisi çek."""
    from app.models.report import Report, ReportFormat

    stmt = (
        select(Report)
        .where(Report.job_id == job_id, Report.report_format == ReportFormat.JSON)
        .order_by(desc(Report.created_at))
        .limit(1)
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if not row or not row.data:
        return {}
    try:
        import json
        data = json.loads(row.data) if isinstance(row.data, str) else row.data
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def _load_context_from_org(
    org_id: str,
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """Load agent results + semantic baselines from CompanyContext."""
    try:
        from app.services.company_context import get_company_context
        from app.services.semantic.store import get_latest_semantic_snapshot

        ctx = await get_company_context(org_id, db)
        if not ctx:
            return {}

        cfo = ctx.last_cfo_result or {}
        dash = cfo.get("dashboard") or cfo
        pnl = dict(dash.get("pnl") or {})
        cashflow = dict(dash.get("cashflow") or {})
        forecast = dict(dash.get("forecast") or {})

        out: dict[str, Any] = {
            "cfo": cfo,
            "chro": ctx.last_chro_result or {},
            "cto": ctx.last_cto_result or {},
            "cmo": ctx.last_cmo_result or {},
            "coo": ctx.last_coo_result or {},
            "pnl": pnl,
            "cashflow": cashflow,
            "forecast": forecast,
            "chro_data": ctx.last_chro_result or {},
            "cto_data": ctx.last_cto_result or {},
            "cmo_data": ctx.last_cmo_result or {},
            "coo_data": ctx.last_coo_result or {},
        }

        if db is not None:
            snap = await get_latest_semantic_snapshot(str(org_id), db)
            if snap is not None:
                vals = snap.values()
                if vals.get("finance.revenue") is not None and "revenue" not in pnl:
                    pnl["revenue"] = vals["finance.revenue"]
                    pnl["revenue_cents"] = vals["finance.revenue"]
                if vals.get("finance.net_margin") is not None:
                    pnl["net_margin"] = vals["finance.net_margin"]
                if vals.get("finance.operating_cashflow") is not None:
                    cashflow["operating"] = vals["finance.operating_cashflow"]
                    cashflow["operating_cents"] = vals["finance.operating_cashflow"]
                if vals.get("finance.runway_months") is not None:
                    scenarios = dict(forecast.get("scenarios") or {})
                    base = dict(scenarios.get("base") or {})
                    base["runway_months"] = vals["finance.runway_months"]
                    scenarios["base"] = base
                    forecast["scenarios"] = scenarios
                out["semantic_metrics"] = vals
                out["semantic_period"] = snap.period.key
                out["pnl"] = pnl
                out["cashflow"] = cashflow
                out["forecast"] = forecast

        return out
    except Exception as exc:
        logger.debug("CompanyContext yüklenemedi: %s", exc)
        return {}


# ── Endpoint'ler ───────────────────────────────────────────────────────────────

@router.post("/cascade/simulate")
async def simulate_cascade(
    req: CascadeSimulateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Zincirleme risk simülasyonu.

    Bir tetikleyici olay (nakit krizi, gelir düşüşü vb.) verildiğinde
    tüm C-Suite domain'lerine zincirleme etkisini hesaplar.

    3 senaryo döner: iyimser / baz / kötümser.
    """
    from app.services.cascade_inputs import measured_baseline_with_basis
    from app.services.cascade_simulator import (
        CascadeInputsMissing,
        TriggerType,
        get_cascade_simulator,
    )

    # Veri yükle
    ctx: dict[str, Any] = {}
    if req.job_id:
        # A job id from the request body, loaded without asking whose it was.
        if req.job_id:
            await load_owned_job(db, req.job_id, current_user)
        report_data = await _load_context_from_job(req.job_id, db)
        ctx = {
            "pnl":      report_data.get("pnl") or {},
            "cashflow": report_data.get("cashflow") or {},
            "forecast": report_data.get("forecast") or {},
        }
    elif req.org_id:
        # The organisation came from the request, never compared with the caller's.
        if not current_user_org_matches(current_user, req.org_id):
            raise HTTPException(status_code=404, detail="Kayıt bulunamadı.")
        org_ctx = await _load_context_from_org(req.org_id, db)
        ctx = {
            "pnl":       org_ctx.get("pnl") or {},
            "cashflow":  org_ctx.get("cashflow") or {},
            "forecast":  org_ctx.get("forecast") or {},
            "chro_data": org_ctx.get("chro_data") or org_ctx.get("chro") or {},
            "cto_data":  org_ctx.get("cto_data") or org_ctx.get("cto") or {},
            "cmo_data":  org_ctx.get("cmo_data") or org_ctx.get("cmo") or {},
            "coo_data":  org_ctx.get("coo_data") or org_ctx.get("coo") or {},
        }

    baseline: dict[str, Any] = {}
    basis_info: dict[str, Any] | None = None
    owner_org = req.org_id or (str(current_user.org_id) if current_user.org_id else None)
    if owner_org and current_user_org_matches(current_user, owner_org):
        baseline, basis = await measured_baseline_with_basis(db, owner_org)
        basis_info = basis.to_dict()
    sim = get_cascade_simulator(**ctx, **baseline)

    # Tetikleyici parametrelerini hazırla
    try:
        trigger = TriggerType(req.trigger)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Geçersiz tetikleyici: {req.trigger}")

    kwargs: dict[str, Any] = {}
    if trigger == TriggerType.CASH_CRISIS:
        if not req.cash_crisis:
            raise HTTPException(status_code=422, detail="cash_crisis parametreleri gerekli")
        kwargs["runway_months"] = req.cash_crisis.runway_months
    elif trigger == TriggerType.REVENUE_DROP:
        if not req.revenue_drop:
            raise HTTPException(status_code=422, detail="revenue_drop parametreleri gerekli")
        kwargs["drop_pct"] = req.revenue_drop.drop_pct
    elif trigger == TriggerType.KEY_PERSON_LOSS:
        if not req.key_person_loss:
            raise HTTPException(status_code=422, detail="key_person_loss parametreleri gerekli")
        kwargs["role"] = req.key_person_loss.role
    elif trigger == TriggerType.MARKET_SHOCK:
        if not req.market_shock:
            raise HTTPException(status_code=422, detail="market_shock parametreleri gerekli (varsayımlarınız)")
        kwargs["usd_try_increase_pct"] = req.market_shock.usd_try_increase_pct
        kwargs["inflation_pct"]        = req.market_shock.inflation_pct

    try:
        result = sim.simulate(trigger, **kwargs)
    except CascadeInputsMissing as exc:
        # No stand-in figure: the request is refused with the inputs the company's data lacks.
        raise HTTPException(status_code=422, detail={"message": str(exc), "missing": exc.missing}) from exc
    except Exception:
        logger.exception("Cascade simülasyonu başarısız org=%s", current_user.org_id)
        raise HTTPException(
            status_code=500,
            detail="Simülasyon tamamlanamadı. Lütfen biraz sonra yeniden deneyin.",
        )

    # The balance's basis (known / assumed, date, months, assumption) travels with the answer.
    return {**result.to_dict(), "baseline_basis": basis_info}


@router.get("/cascade/triggers")
async def list_triggers(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Desteklenen tetikleyici listesi ve parametreleri."""
    return {
        "triggers": [
            {
                "type":        "cash_crisis",
                "label":       "Nakit Krizi",
                "description": "Nakit ömrü kritik eşiğin altına düştüğünde zincirleme etki",
                "params": [
                    {"name": "runway_months", "type": "float", "label": "Kalan Nakit Ömrü (ay)", "default": 2.5},
                ],
            },
            {
                "type":        "revenue_drop",
                "label":       "Gelir Düşüşü",
                "description": "Ani gelir kaybının tüm domainlere etkisi",
                "params": [
                    {"name": "drop_pct", "type": "float", "label": "Düşüş Oranı (0–1)", "default": 0.3},
                ],
            },
            {
                "type":        "key_person_loss",
                "label":       "Kilit Kişi Kaybı",
                "description": "Kritik bir yöneticinin ayrılmasının organizasyona etkisi",
                "params": [
                    {"name": "role", "type": "select", "label": "Rol", "options": ["cto", "cfo", "ceo", "cmo", "chro"]},
                ],
            },
            {
                "type":        "market_shock",
                "label":       "Piyasa Şoku",
                "description": "Kur krizi veya yüksek enflasyonun etkisi",
                "params": [
                    {"name": "usd_try_increase_pct", "type": "float", "label": "USD/TRY Artışı (%)", "default": 30},
                    {"name": "inflation_pct",         "type": "float", "label": "Enflasyon (%)",      "default": 50},
                ],
            },
        ]
    }
