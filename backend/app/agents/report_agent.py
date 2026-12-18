"""
Report Agent — Skill 5 of 5.

Responsibility: Orchestrates generation of multi-sheet Excel reports and
normalized dashboard JSON payloads.

SOLID Refactoring:
- Single Responsibility: Excel rendering delegated to ExcelReportExporter.
- Open/Closed: Exporters implement IReportExporter.
- Interface Segregation: Uses granular report exporter interfaces.

done_when: state['report_paths']['xlsx'] exists on disk AND state['dashboard_json'] is populated.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import UTC, datetime
from typing import Any

from app.agents.state import AgentRunConfig, CFOState, SkillResult
from app.config import get_settings
from app.core.container import get_report_exporter
from app.core.narrative_text import plain_turkish
from app.services.job_state import step_failed_message
from app.services.runway_display import as_stored, runway_for_display

logger = logging.getLogger(__name__)


def _fmt(cents: float) -> float | str:
    """Format cents to major currency float (or string in exporter)."""
    return cents / 100 if isinstance(cents, (int, float)) else cents


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _parts_lira(parts: dict[str, Any] | None) -> dict[str, float] | None:
    """A revenue/expense split (`revenue_split`) from kuruş to lira; None where there is none."""
    return None if not parts else {k.removesuffix("_cents"): v / 100 for k, v in parts.items()}


def _lira(section: dict[str, Any], key: str) -> float | None:
    """A kuruş figure of an agent's result as lira, or None when it was never computed.

    None is "no figure" (the section says `computed: false`, or the agent did not write the key); a real
    zero stays 0.0. The page shows None as "—", never as ₺0.
    """
    value = section.get(key)
    if section.get("computed") is False or not _is_number(value):
        return None
    return value / 100


def _ratio(section: dict[str, Any], key: str) -> float | None:
    """A margin of an agent's result, or None when it was not computed or has no revenue to be a share of."""
    value = section.get(key)
    if section.get("computed") is False or not _is_number(value) or not section.get("revenue"):
        return None
    return value


def _percent(ratio: float | None) -> float | None:
    return None if ratio is None else round(ratio * 100, 1)


def _currency_scope(state: CFOState) -> dict[str, Any]:
    foreign = state.get("foreign_totals") or []
    left_out = sum(int(f.get("rows") or 0) for f in foreign)
    base = state.get("base_currency")
    return {
        "currency": base,
        "base_state": state.get("base_state"),
        "left_out_rows": left_out,
        "by_currency": foreign,
        "note": (f"{left_out} dövizli işlem dahil değil ({', '.join(str(f.get('currency')) for f in foreign)}; "
                 f"{base}'ye çevrilmedi)") if left_out else None,
    }


def _plain_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The alert sentences as plain Turkish text (numbers, months): what the page shows is what is written here."""
    return [{**a, "message": plain_turkish(a["message"])} if isinstance(a.get("message"), str) else a for a in alerts]


def _build_dashboard_json(state: CFOState) -> dict[str, Any]:
    """Build the JSON payload consumed by the frontend dashboard."""
    pnl = state.get("pnl", {})
    cashflow = state.get("cashflow", {})
    forecast = state.get("forecast", {})
    transactions = state.get("transactions", [])
    opex = pnl.get("opex") or {}

    # KPI cards (a figure that was not computed is None, not 0)
    kpis = [
        {
            "label": "Revenue",
            "value": _lira(pnl, "revenue"),
            "format": "currency",
            "trend": None,
        },
        {
            "label": "Net Income",
            "value": _lira(pnl, "net_income"),
            "format": "currency",
            "trend": None,
        },
        {
            "label": "Gross Margin",
            "value": _percent(_ratio(pnl, "gross_margin")),
            "format": "percent",
            "trend": None,
        },
        {
            "label": "Net Cash Flow",
            "value": _lira(cashflow, "net_change"),
            "format": "currency",
            "trend": None,
        },
    ]

    # Add runway KPI if forecast available
    view = runway_for_display(forecast)
    if view.months is not None:
        kpis.append({
            "label": "Cash Runway",
            "value": view.months,
            "format": "months",
            "trend": None,
            # known / assumed / unverified, with its date or assumption sentence; and whose figure it is (the stored
            # report's own, as of the day it was made), so a later screen or PDF does not pass it off as the radar's.
            "basis": as_stored(view.text(), datetime.now(UTC).isoformat()),
        })

    # Add anomaly summary KPI if anomalies detected
    anomalies = state.get("anomalies") or []
    critical_count = sum(1 for a in anomalies if a.get("severity") == "critical")
    high_count = sum(1 for a in anomalies if a.get("severity") == "high")
    if anomalies:
        kpis.append({
            "label": "Anomalies",
            "value": len(anomalies),
            "format": "count",
            "trend": None,
            "critical": critical_count,
            "high": high_count,
        })

    # Recent transactions (last 20)
    recent_transactions = sorted(
        transactions,
        key=lambda t: t.get("transaction_date") or "",
        reverse=True,
    )[:20]

    # All alerts combined
    all_alerts = _plain_alerts(cashflow.get("alerts", []) + forecast.get("alerts", []))

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "kpis": kpis,
        "pnl": {
            # Every figure is None where it was not computed (see `_lira`); a margin is also None with no revenue.
            # `computed: false` + its reason is the section-wide statement (the forecast scenarios' convention).
            "computed": pnl.get("computed", True),
            "not_computed_reason": pnl.get("not_computed_reason"),
            "revenue": _lira(pnl, "revenue"),
            "cogs": _lira(pnl, "cogs"),
            "gross_profit": _lira(pnl, "gross_profit"),
            "gross_margin": _ratio(pnl, "gross_margin"),
            "ebitda": _lira(pnl, "ebitda"),
            "ebitda_margin": _ratio(pnl, "ebitda_margin"),
            "net_income": _lira(pnl, "net_income"),
            "net_margin": _ratio(pnl, "net_margin"),
            # The dated stretch the figures cover (None: no dated row); a margin of one day is not a margin of the company.
            "period_start": pnl.get("period_start"),
            "period_end": pnl.get("period_end"),
            "period_days": pnl.get("period_days"),
            "opex": {k: None if pnl.get("computed") is False else _lira(opex, k) for k in opex},
            "narrative": plain_turkish(pnl.get("narrative", "")),
            # The currency these figures are in, how it was decided, and what was left out of them.
            "currency": pnl.get("currency"),
            "base_state": pnl.get("base_state"),
            "other_currencies": pnl.get("other_currencies", []),
            "currency_note": pnl.get("currency_note"),
            # What the revenue / expense are made of, in lira (None for an analysis of one file): see `revenue_split`.
            "revenue_parts": _parts_lira(pnl.get("revenue_parts")),
            "expense_parts": _parts_lira(pnl.get("expense_parts")),
            "double_count": [
                {**d, **{k.removesuffix("_cents"): d[k] / 100 for k in ("open_cents", "bank_cents", "at_most_cents")}}
                for d in pnl.get("double_count") or []
            ],
        },
        "cashflow": {
            "computed": cashflow.get("computed", True),
            "not_computed_reason": cashflow.get("not_computed_reason"),
            "operating": _lira(cashflow, "operating"),
            "investing": _lira(cashflow, "investing"),
            "financing": _lira(cashflow, "financing"),
            "net_change": _lira(cashflow, "net_change"),
            "monthly_series": cashflow.get("monthly_series", []),
            "narrative": plain_turkish(cashflow.get("narrative", "")),
            "alerts": _plain_alerts(cashflow.get("alerts", [])),
            "currency": cashflow.get("currency"),
            "base_state": cashflow.get("base_state"),
            "other_currencies": cashflow.get("other_currencies", []),
            "currency_note": cashflow.get("currency_note"),
        },
        "forecast": {
            "scenarios": {
                k: {
                    "label": v.get("label"),
                    "description": v.get("description"),
                    "runway_months": v.get("runway_months"),
                    "runway_basis": v.get("runway_basis"),
                    "twelve_month_net": _lira(v, "twelve_month_net"),
                    # False: nothing was projected, so the figure above is null (the page says so, with the reason)
                    "computed": v.get("computed", True),
                    "not_computed_reason": v.get("not_computed_reason"),
                    "months": v.get("months", []),
                }
                for k, v in forecast.get("scenarios", {}).items()
            },
            "narrative": plain_turkish(forecast.get("narrative", "")),
            # The runway with its basis (proven balance, date, burn) or why there is none.
            "runway": forecast.get("runway"),
            "alerts": _plain_alerts(forecast.get("alerts", [])),
            "limited_history": forecast.get("limited_history"),
        },
        "anomalies": state.get("anomalies", []),
        "anomaly_narrative": state.get("anomaly_narrative", ""),
        "triggered_alerts": state.get("triggered_alerts", []),

        # Budget agent
        "budget": state.get("budget"),

        # Tax agent — its own shape, in kuruş, which is what the tax page
        # reads (tax.vat.net_vat_payable, tax.reference_month, tax.paid). This
        # block used to be flattened into keys the page never read; nobody
        # noticed because the router skipped the tax agent on every run
        # (plan v8 §A2), so the block was always None.
        "tax": dict(state["tax"]) if state.get("tax") else None,

        # Multi-period agent
        "multi_period": state.get("multi_period"),

        "alerts": all_alerts,
        "recent_transactions": recent_transactions,
        "transaction_count": len(transactions),
        # Everything below (anomalies, trends, tax, rankings) read rows of ONE currency. How many rows in
        # other currencies are not in it, and why, is said here and shown next to those lists.
        "currency_scope": _currency_scope(state),

        # Confidence decomposition — why min_confidence is what it is
        "min_confidence": state.get("min_confidence"),
        "confidence_breakdown": state.get("confidence_breakdown"),
        "verifier_verdict": state.get("verifier_verdict"),
    }


def _write_excel(
    pnl: dict[str, Any],
    cashflow: dict[str, Any],
    forecast: dict[str, Any],
    output_path: str,
    locale: str | None = None,
) -> str:
    """Delegates to ExcelReportExporter resolved from DI container; `locale` is the organisation's stored locale."""
    exporter = get_report_exporter()
    return exporter.export(pnl, cashflow, forecast, output_path, locale=locale)


async def _org_locale(org_id: str | None) -> str | None:
    """The organisation's stored locale ("tr-TR"), None for a run that belongs to no organisation (the report is then Turkish)."""
    if not org_id:
        return None
    from sqlalchemy import select

    from app.database import session_factory
    from app.models.organization import Organization

    async with session_factory()() as db:
        return (await db.execute(select(Organization.locale).where(Organization.id == str(org_id)))).scalar_one_or_none()


async def run_report(state: CFOState, config: AgentRunConfig) -> SkillResult:
    """
    Report Skill.
    done_when: state['report_paths']['xlsx'] exists AND state['dashboard_json'] is populated.
    """
    pnl = state.get("pnl", {})
    cashflow = state.get("cashflow", {})
    forecast = state.get("forecast", {})

    if not pnl or not cashflow:
        return SkillResult(
            ok=False,
            detail="P&L or cash flow data missing — cannot generate report.",
            halt=True,
        )

    try:
        settings = get_settings()
        job_id = state.get("job_id", "unknown")

        # Ensure output directory exists
        output_dir = os.path.join(settings.storage_local_path, "reports", job_id)
        os.makedirs(output_dir, exist_ok=True)

        xlsx_path = os.path.join(output_dir, "financial_report.xlsx")
        await asyncio.to_thread(_write_excel, pnl, cashflow, forecast, xlsx_path, await _org_locale(state.get("org_id")))

        dashboard_json = _build_dashboard_json(state)

        return SkillResult(
            ok=True,
            patch={
                "report_paths": {"xlsx": xlsx_path},
                "dashboard_json": dashboard_json,
            },
            confidence=1.0,
            detail=f"Report generated: {xlsx_path}",
        )
    except Exception:
        logger.exception("Report agent failed for job=%s", state.get("job_id"))
        return SkillResult(ok=False, detail=step_failed_message("Rapor"))
