"""
Unified Executive Report Service

Builds a single comprehensive report combining all available C-Suite agent results
from the CompanyContext. Used by:
  - POST /reports/unified/{org_id}     → JSON summary
  - POST /reports/unified/{org_id}/pdf → PDF download

Data sources (all optional, taken from CompanyContext):
  - CFO: P&L, Cash Flow, Forecast, Anomalies, Alerts
  - CTO: Infrastructure, Tech Debt, Incidents, Velocity
  - CMO: Campaigns, Funnel, Cohort
  - COO: Processes, SLA, Operations Score
  - CHRO: Headcount, Attrition, Compensation
  - Risk: Risk Register, KRIs
  - CEO: Cross-risks, Strategic Priorities, Board Deck

Output: Structured dict + WeasyPrint HTML/PDF
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from app.core.branding import get_brand
from app.core.currency_totals import fmt_compact
from app.services.agent_figures import (
    NO_DATA,
    REPLACEMENT_COST_NOTE,
    marketing_figures,
    people_figures,
    risk_level,
    risk_score,
    sla_breach_rate,
)
from app.services.cloud_waste import waste_amount
from app.services.cross_risk_coverage import assessed_cross_risks
from app.services.pdf_escape import escape_tree
from app.services.runway_display import runway_statement
from app.services.tech_risk import tech_score
from app.services.velocity_trend import trend_text

logger = logging.getLogger(__name__)


# ── Formatter helpers ─────────────────────────────────────────────────────────

def _fmt_tl(cents: int | float | None, currency: str | None = None) -> str:
    """Kuruş input (the CTO, CMO and CHRO results), labelled only when a currency is known. None: nobody measured it."""
    return NO_DATA if cents is None else fmt_compact(cents / 100, currency)


def _fmt_lira(lira: int | float | None, currency: str | None = None) -> str:
    """Already-major-unit input (CFO scalars from Report.data / report_agent._fmt boundary)."""
    return NO_DATA if lira is None else fmt_compact(lira, currency)   # None: never computed, not 0


def _pct(v: float | None) -> str:
    if v is None:
        return NO_DATA
    return f"%{v * 100:.1f}"


def _score(v: float | None, scale: float = 10.0) -> str:
    if v is None:
        return NO_DATA
    return f"{v:.1f}/{scale:.0f}"


def _said(v: float | None, text: str) -> str:
    """`text` is a format string for the value."""
    return NO_DATA if v is None else text.format(v)


# ── Section builders ──────────────────────────────────────────────────────────

def _build_cfo_section(cfo: dict[str, Any], live_runway: dict[str, Any] | None = None) -> dict[str, Any]:
    pnl      = cfo.get("pnl")      or {}
    cfo.get("cashflow") or {}
    forecast = cfo.get("forecast") or {}
    anomalies = cfo.get("anomalies") or []
    alerts    = cfo.get("alerts")   or []

    base = (forecast.get("scenarios") or {}).get("base") or {}
    cur = pnl.get("currency")  # the currency the P&L states; bare when it states none
    statement = runway_statement(forecast, cfo.get("generated_at"), live_runway)

    return {
        "section": "CFO — Finansal Durum",
        "metrics": {
            "revenue":         _fmt_lira(pnl.get("revenue"), cur),
            "gross_profit":    _fmt_lira(pnl.get("gross_profit"), cur),
            "gross_margin":    _pct(pnl.get("gross_margin")),
            "ebitda":          _fmt_lira(pnl.get("ebitda"), cur),
            "ebitda_margin":   _pct(pnl.get("ebitda_margin")),
            "net_income":      _fmt_lira(pnl.get("net_income"), cur),
            "net_margin":      _pct(pnl.get("net_margin")),
            "cash_runway":     statement.headline + (f" · {statement.stored_note}" if statement.stored_note else ""),
            "forecast_12m":    _fmt_lira(base.get("twelve_month_net"), cur),
        },
        "critical_alerts": [a for a in alerts if a.get("level") == "critical"],
        "anomaly_count":   len(anomalies),
        "anomaly_critical": sum(1 for a in anomalies if a.get("severity") == "critical"),
    }


def _build_cto_section(cto: dict[str, Any]) -> dict[str, Any]:
    summary  = (cto.get("cto_summary") or {})
    infra    = cto.get("infra")      or {}
    debt     = cto.get("tech_debt")  or {}
    velocity = cto.get("velocity")   or {}
    incidents = cto.get("incidents") or {}
    waste, waste_is = waste_amount(infra)

    return {
        "section": "CTO — Teknoloji Sağlığı",
        "metrics": {
            "health_score":    _score(tech_score(summary)),
            "infra_cost":      _fmt_tl(infra.get("total_cost_cents")),
            "infra_waste":     f"{_fmt_tl(waste)} ({waste_is})" if waste else _fmt_tl(infra.get("waste_estimate_cents")),
            "debt_score":      _score(debt.get("debt_score")),
            "velocity_trend":  trend_text(velocity),
            "incidents_total": incidents.get("total_incidents", NO_DATA),
            "mttr_hours":      _said(incidents.get("mttr_hours"), "{:.1f}"),
        },
        "quick_wins": summary.get("quick_wins") or [],
        "top_risks":  summary.get("top_risks")  or [],
    }


def _build_cmo_section(cmo: dict[str, Any]) -> dict[str, Any]:
    summary   = cmo.get("cmo_summary") or {}
    funnel    = cmo.get("funnel")      or {}
    figures   = marketing_figures(cmo)

    return {
        "section": "CMO — Pazarlama Etkinliği",
        "metrics": {
            "marketing_score":   _score(summary.get("overall_marketing_score")),
            "growth_score":      _score(summary.get("growth_efficiency_score")),
            "overall_roas":      _said(figures.roas, "{:.2f}x"),
            "blended_cac":       _fmt_tl(figures.cac_cents),
            "total_spend":       _fmt_tl(figures.spend_cents),
            "conversion_rate":   _pct(funnel.get("overall_conversion_rate")),
            "ltv_cac_ratio":     _said(figures.ltv_cac, "{:.2f}x"),
            "retention_30d":     _pct(figures.retention_30d),
        },
        "top_risks":  summary.get("top_risks")  or [],
        "quick_wins": summary.get("quick_wins") or [],
    }


def _build_coo_section(coo: dict[str, Any]) -> dict[str, Any]:
    summary = coo.get("coo_summary") or {}

    return {
        "section": "COO — Operasyonel Verimlilik",
        "metrics": {
            "ops_score":   _score(summary.get("overall_ops_score")),
            "sla_breach":  _pct(sla_breach_rate(coo)),
        },
        "top_risks":  summary.get("top_risks")  or [],
        "quick_wins": summary.get("quick_wins") or [],
    }


def _build_chro_section(chro: dict[str, Any]) -> dict[str, Any]:
    summary = chro.get("chro_summary") or {}
    figures = people_figures(chro)
    cost = figures.replacement_cost_cents

    return {
        "section": "CHRO — İnsan Kaynakları",
        "metrics": {
            "hr_score":         _score(figures.health_score),
            "total_headcount":  _said(figures.headcount, "{:.0f}"),
            # The departures list states no period, so there is no yearly rate to show: the count is what is known.
            "departures":       _said(figures.departures, "{:.0f}"),
            "cost_of_attrition": f"{_fmt_tl(cost)} ({REPLACEMENT_COST_NOTE})" if cost else _fmt_tl(cost),
            "avg_salary":       _fmt_tl(figures.avg_salary_cents),
            "below_market_pct": _pct(figures.below_market),
        },
        "top_risks":  summary.get("top_risks")  or [],
        "quick_wins": summary.get("quick_wins") or [],
    }


def _build_risk_section(risk: dict[str, Any]) -> dict[str, Any]:
    summary = risk.get("risk_summary") or {}

    return {
        "section": "Risk — Kurumsal Risk Yönetimi",
        "metrics": {
            "risk_score":  _score(risk_score(risk)),   # 0 good, 10 bad
            "risk_level":  risk_level(risk) or NO_DATA,
        },
        "top_risks": (summary.get("top_risks") or [])[:5],
    }


def _build_ceo_section(ceo: dict[str, Any]) -> dict[str, Any]:
    return {
        "section": "CEO — Stratejik Sentez",
        "cross_risks":          assessed_cross_risks(ceo),  # None = nobody assessed them, [] = none found
        "strategic_priorities": ceo.get("strategic_priorities") or [],
        "board_deck_summary":   (ceo.get("board_deck") or {}).get("one_page_summary", ""),
        "agents_used":          ceo.get("agents_used") or [],
    }


# ── Main builder ──────────────────────────────────────────────────────────────

def build_unified_report(
    ctx_data: dict[str, Any],
    company_name: str | None = None,
    reporting_period: str | None = None,
    live_runway: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build a structured unified executive report from CompanyContext data.

    Args:
        ctx_data: CompanyContext.to_dict() output
        company_name: Optional company name override
        reporting_period: Optional period string
        live_runway: the company's measured runway block (radar), when the caller has the database

    Returns:
        Structured report dict with per-agent sections + executive summary
    """
    cfo  = ctx_data.get("last_cfo_result")        or {}
    cto  = ctx_data.get("last_cto_result")        or {}
    cmo  = ctx_data.get("last_cmo_result")        or {}
    coo  = ctx_data.get("last_coo_result")        or {}
    chro = ctx_data.get("last_chro_result")       or {}
    risk = ctx_data.get("last_risk_result")       or {}
    ceo  = ctx_data.get("last_ceo_result")        or {}

    sections = []
    agents_available = []

    if cfo:
        sections.append(_build_cfo_section(cfo, live_runway))
        agents_available.append("CFO")
    if cto:
        sections.append(_build_cto_section(cto))
        agents_available.append("CTO")
    if cmo:
        sections.append(_build_cmo_section(cmo))
        agents_available.append("CMO")
    if coo:
        sections.append(_build_coo_section(coo))
        agents_available.append("COO")
    if chro:
        sections.append(_build_chro_section(chro))
        agents_available.append("CHRO")
    if risk:
        sections.append(_build_risk_section(risk))
        agents_available.append("Risk")
    if ceo:
        sections.append(_build_ceo_section(ceo))
        agents_available.append("CEO Sentezi")

    # Executive summary — top-level KPIs
    exec_summary: dict[str, Any] = {
        "company_name":    company_name or ctx_data.get("company_name") or "Şirket",
        "reporting_period": reporting_period or ctx_data.get("reporting_period") or "",
        "agents_available": agents_available,
        "generated_at":    datetime.now(UTC).isoformat(),
    }

    # CFO headline
    if cfo:
        pnl = cfo.get("pnl") or {}
        exec_summary["headline_revenue"]    = _fmt_lira(pnl.get("revenue"), pnl.get("currency"))
        exec_summary["headline_net_margin"] = _pct(pnl.get("net_margin"))

    # Cross-risks from CEO
    if ceo:
        cross_risks = assessed_cross_risks(ceo)
        exec_summary["cross_risk_count"] = None if cross_risks is None else len(cross_risks)
        exec_summary["strategic_priority_count"] = len(ceo.get("strategic_priorities") or [])

    return {
        "executive_summary": exec_summary,
        "sections":          sections,
        "raw": {
            "cfo":  cfo  or None,
            "cto":  cto  or None,
            "cmo":  cmo  or None,
            "coo":  coo  or None,
            "chro": chro or None,
            "risk": risk or None,
            "ceo":  ceo  or None,
        },
    }


# ── PDF generation ────────────────────────────────────────────────────────────

def _build_unified_html(report: dict[str, Any]) -> str:
    """Convert unified report to HTML for WeasyPrint."""
    report   = escape_tree(report)  # company, section names, metric values, risks, wins: all typed or derived from typed text
    summary  = report["executive_summary"]
    sections = report["sections"]

    company    = summary["company_name"]
    period     = summary.get("reporting_period", "")
    agents     = ", ".join(summary["agents_available"])
    gen_at     = datetime.now(UTC).strftime("%d %B %Y, %H:%M UTC")
    brand_name = get_brand().name
    revenue    = summary.get("headline_revenue", "—")
    net_margin = summary.get("headline_net_margin", "—")
    risk_count = summary.get("cross_risk_count")
    risk_text  = "Değerlendirilmedi" if risk_count is None else risk_count

    # Build sections HTML
    sections_html = ""
    for sec in sections:
        metrics = sec.get("metrics") or {}
        risks   = (sec.get("top_risks") or sec.get("cross_risks") or [])[:3]
        wins    = (sec.get("quick_wins") or [])[:2]

        metrics_html = "".join(
            f'<tr><td class="k">{k.replace("_", " ").title()}</td>'
            f'<td class="v">{v}</td></tr>'
            for k, v in metrics.items()
        )

        risks_html = "".join(
            f'<li class="risk-item sev-{r.get("severity", "medium")}">'
            f'{r.get("message", r.get("title", str(r)))[:120]}</li>'
            for r in risks
            if isinstance(r, dict)
        )

        wins_html = "".join(
            f'<li>{w.get("action", str(w))[:100]}</li>'
            for w in wins
            if isinstance(w, dict)
        )

        sections_html += f"""
        <div class="section">
          <h2>{sec["section"]}</h2>
          {f'<table class="metrics">{metrics_html}</table>' if metrics_html else ""}
          {f'<div class="sub-head">Riskler</div><ul class="risk-list">{risks_html}</ul>' if risks_html else ""}
          {f'<div class="sub-head">Hızlı Kazanımlar</div><ul class="wins-list">{wins_html}</ul>' if wins_html else ""}
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8"/>
<title>Yönetim Raporu — {company}</title>
<style>
  @page {{ size: A4; margin: 20mm 15mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: 'Arial', sans-serif; font-size: 11px; color: #1a1a2e; line-height: 1.4; }}
  .header {{ border-bottom: 3px solid #6D28D9; padding-bottom: 10px; margin-bottom: 16px; }}
  .header h1 {{ font-size: 20px; color: #6D28D9; margin: 0 0 4px; }}
  .header-meta {{ display: flex; gap: 24px; font-size: 10px; color: #6b7280; }}
  .kpi-bar {{ display: flex; gap: 16px; background: #f5f3ff; border-radius: 6px; padding: 10px 14px; margin-bottom: 16px; }}
  .kpi-item {{ text-align: center; }}
  .kpi-label {{ font-size: 9px; color: #6b7280; text-transform: uppercase; }}
  .kpi-value {{ font-size: 16px; font-weight: bold; color: #4C1D95; }}
  .section {{ margin-bottom: 16px; page-break-inside: avoid; }}
  .section h2 {{ font-size: 12px; font-weight: bold; color: #4C1D95; border-left: 3px solid #6D28D9; padding-left: 8px; margin: 0 0 8px; }}
  .metrics {{ width: 100%; border-collapse: collapse; font-size: 10px; }}
  .metrics td {{ padding: 3px 6px; }}
  .metrics tr:nth-child(even) {{ background: #f9fafb; }}
  .metrics .k {{ color: #6b7280; width: 45%; }}
  .metrics .v {{ font-weight: 600; }}
  .sub-head {{ font-size: 9px; font-weight: bold; color: #6b7280; text-transform: uppercase; margin: 8px 0 4px; }}
  .risk-list, .wins-list {{ margin: 0; padding-left: 14px; font-size: 10px; }}
  .risk-list li {{ margin-bottom: 2px; }}
  .risk-item.sev-critical {{ color: #DC2626; }}
  .risk-item.sev-high {{ color: #D97706; }}
  .footer {{ border-top: 1px solid #e5e7eb; padding-top: 6px; font-size: 9px; color: #9ca3af; text-align: center; }}
</style>
</head>
<body>
<div class="header">
  <h1>Yönetim Kurulu Raporu — {company}</h1>
  <div class="header-meta">
    <span>📅 {period or gen_at}</span>
    <span>🤖 Agentlar: {agents}</span>
    <span>⏱ Oluşturuldu: {gen_at}</span>
  </div>
</div>

<div class="kpi-bar">
  <div class="kpi-item">
    <div class="kpi-label">Gelir</div>
    <div class="kpi-value">{revenue}</div>
  </div>
  <div class="kpi-item">
    <div class="kpi-label">Net Marj</div>
    <div class="kpi-value">{net_margin}</div>
  </div>
  <div class="kpi-item">
    <div class="kpi-label">Aktif Agent</div>
    <div class="kpi-value">{len(summary["agents_available"])}</div>
  </div>
  <div class="kpi-item">
    <div class="kpi-label">Cross Risk</div>
    <div class="kpi-value">{risk_text}</div>
  </div>
</div>

{sections_html}

<div class="footer">
  Gizlilik: Bu rapor {brand_name} tarafından {gen_at} tarihinde üretilmiştir. Yalnızca yönetim kurulu kullanımı içindir.
</div>
</body>
</html>"""


def generate_unified_pdf(
    ctx_data: dict[str, Any],
    company_name: str | None = None,
    reporting_period: str | None = None,
    live_runway: dict[str, Any] | None = None,
) -> bytes:
    """
    Generate a multi-section board PDF from CompanyContext data.
    Returns raw PDF bytes.
    """
    report = build_unified_report(ctx_data, company_name, reporting_period, live_runway)
    html   = _build_unified_html(report)

    try:
        from weasyprint import HTML as WeasyHTML

        from app.services.pdf_fetch import deny_fetcher
        pdf_bytes: bytes = WeasyHTML(string=html, url_fetcher=deny_fetcher()).write_pdf()
        return pdf_bytes
    except ImportError:
        logger.error("WeasyPrint not installed — cannot generate PDF")
        raise RuntimeError("WeasyPrint is required for PDF generation. Run: pip install weasyprint")
    except Exception as exc:
        logger.error("PDF generation failed: %s", exc)
        raise
