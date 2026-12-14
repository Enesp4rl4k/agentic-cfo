"""
Executive Report PDF — Board-ready single-page financial summary.

Generates a professional A4 PDF suitable for management board presentations.
Content: P&L summary + Cash Flow + 12-month forecast + anomaly count.

Uses WeasyPrint (already in requirements.txt) with embedded CSS.
No external font or image dependencies.

Usage:
    from app.services.executive_report_pdf import generate_executive_report
    pdf_bytes = generate_executive_report(dashboard_data, company_name="<şirket adı>")
"""
from __future__ import annotations

import html
import logging
from datetime import UTC, datetime
from functools import partial
from typing import Any

from app.core.clock import business_month
from app.core.currency_totals import MISSING_MARK, fmt_compact
from app.services.dashboard_contract import period_opex
from app.services.pdf_escape import css_string, escape_tree
from app.services.runway_display import (
    STORED_LABEL,
    RunwayStatement,
    runway_for_display,
    runway_statement,
    stored_when,
)

logger = logging.getLogger(__name__)


def _fmt(cents: int | float, currency: str | None = None) -> str:
    """Format kuruş (raw pipeline series, e.g. monthly_series), labelled with the report's currency (or bare)."""
    return fmt_compact(cents / 100, currency)


def _fmt_lira(lira: int | float | None, currency: str | None = None) -> str:
    """Format an already-major-unit value (Report.data scalars — report_agent._fmt boundary). None: "—"."""
    return fmt_compact(lira, currency)


def _pct(v: float | None) -> str:
    return MISSING_MARK if v is None else f"%{v*100:.1f}"


def _sign_class(value: int | float | None) -> str:
    """No colour for a figure that was not computed: it is neither a gain nor a loss."""
    if value is None:
        return "neutral"
    return "positive" if value >= 0 else "negative"


def _scenario_runway(forecast: dict[str, Any], key: str, base_text: str | None = None) -> str:
    """The runway cell of one scenario row. Scenario rows are what-ifs, never measurements.

    The base row is the runway as the headline shows it (value, basis, "bilinmiyor"). The other rows are derived
    from that base: with an unknown base they are unknown, with an unproven one they say it.
    """
    base = runway_for_display(forecast)
    if key == "base":
        return base_text if base_text is not None else base.text()
    view = runway_for_display(forecast, key)
    if base.months is None or view.months is None:
        return "bilinmiyor (senaryo; temel nakit ömrü bilinmiyor)" if base.months is None else "bilinmiyor"
    note = "" if base.proven else f"; temel nakit ömrü {'varsayıma dayanıyor' if base.basis == 'assumed' else 'doğrulanmadı'}"
    return f"{view.short()} (senaryo — varsayım{note})"


def _build_html(
    dashboard: dict[str, Any],
    company_name: str,
    period: str,
    generated_at: str,
    live_runway: dict[str, Any] | None = None,
) -> str:
    # The company name and period are typed by a person. In the page margin they sit inside a CSS string
    # (a quote or backslash would end it, `</style>` would end the sheet), in the body inside HTML.
    margin_text = css_string(f"{company_name} · {period} · {generated_at}")
    company_name = html.escape(company_name)
    period = html.escape(period)
    # Cut BEFORE escaping: a cut after it can end inside an entity ("&am") and print it as text.
    narrative = escape_tree(str((dashboard.get("pnl") or {}).get("narrative") or "")[:400])
    forecast_narrative = escape_tree(str((dashboard.get("forecast") or {}).get("narrative") or "")[:300])
    live_runway = escape_tree(live_runway) if live_runway is not None else None  # a block read from the database
    dashboard = escape_tree(dashboard)  # every string the data carries; the f-strings below interpolate it as is
    pnl      = dashboard.get("pnl") or {}
    # Every amount on the page is in the currency the P&L states, or bare when it states none.
    cur = pnl.get("currency")
    fmt_k = partial(_fmt, currency=cur)
    fmt_lira = partial(_fmt_lira, currency=cur)
    cashflow = dashboard.get("cashflow") or {}
    forecast = dashboard.get("forecast") or {}
    anomalies = dashboard.get("anomalies") or []

    # The runway the page states: the radar's measured one when it is at hand (its assumption label and statement
    # date), else this report's own figure labelled as such; a report's own figure is never passed off as current.
    statement: RunwayStatement = runway_statement(forecast, dashboard.get("generated_at"), live_runway)
    runway_view = statement.view
    runway_text = statement.headline + (f" · {statement.stored_note}" if statement.stored_note else "")
    report_day = stored_when(dashboard.get("generated_at"))

    cf_alerts = cashflow.get("alerts") or []
    fc_alerts = forecast.get("alerts") or []
    critical_count = sum(1 for a in cf_alerts + fc_alerts if a.get("level") == "critical")
    warning_count  = sum(1 for a in cf_alerts + fc_alerts if a.get("level") == "warning")

    # Anomaly severity breakdown
    anom_critical = sum(1 for a in anomalies if a.get("severity") == "critical")
    anom_high     = sum(1 for a in anomalies if a.get("severity") == "high")

    # Monthly series for sparkline-like table
    monthly = cashflow.get("monthly_series") or []
    monthly_rows = ""
    for entry in sorted(monthly, key=lambda x: x.get("month", ""))[-6:]:
        net = entry.get("net", 0)
        monthly_rows += f"""
        <tr>
          <td class="month-cell">{entry.get('month', '')}</td>
          <td class="amount-cell income">{fmt_k(entry.get('in', 0))}</td>
          <td class="amount-cell expense">{fmt_k(entry.get('out', 0))}</td>
          <td class="amount-cell {_sign_class(net)}">{fmt_k(net)}</td>
        </tr>"""

    # OpEx top 3
    opex = pnl.get("opex") or {}
    top_opex = sorted(
        [(k, v) for k, v in opex.items() if v and v > 0],
        key=lambda x: -x[1]
    )[:3]
    opex_rows = "".join(
        f'<tr><td class="opex-name">{k.replace("_"," ").title()}</td>'
        f'<td class="opex-amt">{fmt_lira(v)}</td></tr>'
        for k, v in top_opex
    )

    # Forecast scenarios
    scenarios = forecast.get("scenarios") or {}
    scenario_rows = ""
    for key in ["pessimistic", "base", "optimistic"]:
        sc = scenarios.get(key) or {}
        net12 = sc.get("twelve_month_net")
        label = str(sc.get("label", key))
        row_class = "base-row" if key == "base" else ""
        scenario_rows += f"""
        <tr class="{row_class}">
          <td>{label} <span style="color:#64748b">(senaryo — varsayım)</span></td>
          <td class="{_sign_class(net12)}">{fmt_lira(net12)}</td>
          <td>{_scenario_runway(forecast, key, statement.headline)}</td>
        </tr>"""

    # Narrative
    # What the figures leave out: other currencies (not converted), or a company currency not yet confirmed.
    currency_note = str(pnl.get("currency_note") or "")

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<style>
@page {{
  size: A4;
  margin: 1.2cm 1.5cm;
  @bottom-center {{
    content: "{margin_text}";
    font-size: 7pt;
    color: #94a3b8;
  }}
  @bottom-right {{
    content: counter(page) " / " counter(pages);
    font-size: 7pt;
    color: #94a3b8;
  }}
}}

* {{ box-sizing: border-box; margin: 0; padding: 0; }}

body {{
  font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
  font-size: 9pt;
  color: #1e293b;
  background: #fff;
  line-height: 1.4;
}}

/* ── Header bar ── */
.header {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 3px solid #2563eb;
  padding-bottom: 0.3cm;
  margin-bottom: 0.4cm;
}}
.header-left h1 {{
  font-size: 16pt;
  font-weight: 800;
  color: #0f172a;
  letter-spacing: -0.02em;
}}
.header-left .subtitle {{
  font-size: 9pt;
  color: #64748b;
  margin-top: 0.05cm;
}}
.header-right {{
  text-align: right;
  font-size: 8pt;
  color: #64748b;
}}
.header-right .period {{
  font-size: 11pt;
  font-weight: 700;
  color: #2563eb;
}}

/* ── KPI strip ── */
.kpi-strip {{
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 0.25cm;
  margin-bottom: 0.4cm;
}}
.kpi-card {{
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 5px;
  padding: 0.25cm 0.3cm;
}}
.kpi-label {{
  font-size: 7pt;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: #64748b;
  margin-bottom: 0.05cm;
}}
.kpi-value {{
  font-size: 12pt;
  font-weight: 800;
  color: #0f172a;
  letter-spacing: -0.01em;
}}
.kpi-sub {{
  font-size: 7pt;
  color: #64748b;
  margin-top: 0.02cm;
}}
.positive {{ color: #16a34a !important; }}
.negative {{ color: #dc2626 !important; }}
.warning-color {{ color: #d97706 !important; }}

/* ── Section layout ── */
.section-grid {{
  display: grid;
  grid-template-columns: 1.4fr 1fr;
  gap: 0.3cm;
  margin-bottom: 0.35cm;
}}
.section-grid-3 {{
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 0.3cm;
  margin-bottom: 0.35cm;
}}
.section {{
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 5px;
}}
.section-header {{
  background: #1e3a5f;
  color: #fff;
  padding: 0.15cm 0.3cm;
  font-size: 8pt;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  border-radius: 4px 4px 0 0;
}}
.section-body {{
  padding: 0.25cm 0.3cm;
}}

/* ── Tables ── */
table {{ width: 100%; border-collapse: collapse; }}
th {{
  font-size: 7pt;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748b;
  padding: 0.1cm 0.15cm;
  text-align: left;
  border-bottom: 1px solid #e2e8f0;
}}
td {{
  font-size: 8.5pt;
  padding: 0.12cm 0.15cm;
  border-bottom: 1px solid #f1f5f9;
}}
tr:last-child td {{ border-bottom: none; }}
tr.base-row td {{ font-weight: 700; background: #eff6ff; }}
.amount-cell {{ text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }}
.month-cell {{ color: #64748b; font-size: 8pt; }}
.income  {{ color: #16a34a; }}
.expense {{ color: #dc2626; }}
.opex-name {{ color: #334155; }}
.opex-amt  {{ text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }}

/* ── Narrative ── */
.narrative-box {{
  background: #f0f9ff;
  border-left: 3px solid #2563eb;
  border-radius: 0 4px 4px 0;
  padding: 0.2cm 0.3cm;
  font-size: 8pt;
  color: #334155;
  line-height: 1.5;
  margin-bottom: 0.3cm;
  font-style: italic;
}}

/* ── Alert strip ── */
.alert-strip {{
  display: flex;
  gap: 0.2cm;
  margin-bottom: 0.3cm;
}}
.alert-badge {{
  display: flex;
  align-items: center;
  gap: 0.1cm;
  padding: 0.1cm 0.2cm;
  border-radius: 4px;
  font-size: 8pt;
  font-weight: 700;
}}
.alert-critical {{ background: #fee2e2; color: #dc2626; }}
.alert-warning  {{ background: #fff7ed; color: #d97706; }}
.alert-anomaly  {{ background: #faf5ff; color: #7c3aed; }}
.alert-ok       {{ background: #f0fdf4; color: #16a34a; }}

/* ── Footer note ── */
.footer-note {{
  border-top: 1px solid #e2e8f0;
  padding-top: 0.2cm;
  font-size: 7pt;
  color: #94a3b8;
  text-align: center;
}}
</style>
</head>
<body>

<!-- Header -->
<div class="header">
  <div class="header-left">
    <h1>{company_name}</h1>
    <div class="subtitle">Yönetim Kurulu Finansal Özeti — AI CFO Analizi</div>
  </div>
  <div class="header-right">
    <div class="period">{period}</div>
    <div>Oluşturulma: {generated_at}</div>
  </div>
</div>

<!-- Alert strip -->
<div class="alert-strip">
  {'<div class="alert-badge alert-critical">⚠ ' + str(critical_count) + ' Kritik Uyarı</div>' if critical_count > 0 else '<div class="alert-badge alert-ok">✓ Kritik Uyarı Yok</div>'}
  {'<div class="alert-badge alert-warning">▲ ' + str(warning_count) + ' Uyarı</div>' if warning_count > 0 else ''}
  {'<div class="alert-badge alert-anomaly">◆ ' + str(anom_critical + anom_high) + ' Yüksek Anomali</div>' if (anom_critical + anom_high) > 0 else ''}
  {'<div class="alert-badge alert-warning">⏳ Nakit Ömrü: ' + runway_text + (' — izlemede' if runway_view.watch else '') + '</div>' if runway_view.in_sight else ''}
</div>

<!-- KPI Strip -->
<div class="kpi-strip">
  <div class="kpi-card">
    <div class="kpi-label">Ciro</div>
    <div class="kpi-value">{fmt_lira(pnl.get('revenue'))}</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Brüt Kâr</div>
    <div class="kpi-value">{fmt_lira(pnl.get('gross_profit'))}</div>
    <div class="kpi-sub">{_pct(pnl.get('gross_margin'))} marj</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">FAVÖK</div>
    <div class="kpi-value {_sign_class(pnl.get('ebitda'))}">{fmt_lira(pnl.get('ebitda'))}</div>
    <div class="kpi-sub">{_pct(pnl.get('ebitda_margin'))} marj</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Net Kâr</div>
    <div class="kpi-value {_sign_class(pnl.get('net_income'))}">{fmt_lira(pnl.get('net_income'))}</div>
    <div class="kpi-sub">{_pct(pnl.get('net_margin'))} marj</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Net Nakit</div>
    <div class="kpi-value {_sign_class(cashflow.get('net_change'))}">{fmt_lira(cashflow.get('net_change'))}</div>
    <div class="kpi-sub">Nakit ömrü: {runway_text}</div>
  </div>
</div>

<!-- CFO Narrative -->
{f'<div class="narrative-box">{narrative}</div>' if narrative else ""}
{f'<div class="narrative-box" style="border-left-color:#d97706">{currency_note}</div>' if currency_note else ""}

<!-- Main grid: Cash Flow + OpEx -->
<div class="section-grid">
  <!-- Monthly Cash Flow -->
  <div class="section">
    <div class="section-header">Aylık Nakit Akışı (Son 6 Ay)</div>
    <div class="section-body">
      <table>
        <thead><tr><th>Ay</th><th style="text-align:right">Giriş</th><th style="text-align:right">Çıkış</th><th style="text-align:right">Net</th></tr></thead>
        <tbody>{monthly_rows or "<tr><td colspan='4' style='color:#94a3b8;text-align:center'>Aylık veri yok</td></tr>"}</tbody>
      </table>
    </div>
  </div>

  <!-- OpEx Breakdown -->
  <div class="section">
    <div class="section-header">Faaliyet Giderleri (Top 3)</div>
    <div class="section-body">
      <table>
        <thead><tr><th>Kategori</th><th style="text-align:right">Tutar</th></tr></thead>
        <tbody>
          {opex_rows or "<tr><td colspan='2' style='color:#94a3b8'>Gider verisi yok</td></tr>"}
          <tr style="font-weight:700;border-top:2px solid #e2e8f0">
            <td>Toplam Faaliyet Gideri</td>
            <td class="opex-amt">{fmt_lira(period_opex(pnl))}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</div>

<!-- Forecast scenarios -->
<div class="section" style="margin-bottom:0.35cm">
  <div class="section-header">12 Aylık Tahmin — 3 Senaryo (senaryo — varsayım, ölçüm değil)</div>
  <div class="section-body">
    <table>
      <thead><tr><th>Senaryo</th><th style="text-align:right">12 Aylık Net</th><th>Nakit Ömrü</th></tr></thead>
      <tbody>{scenario_rows or "<tr><td colspan='3' style='color:#94a3b8'>Tahmin verisi yok</td></tr>"}</tbody>
    </table>
    {f'<div style="margin-top:0.2cm;font-size:7.5pt;color:#475569;font-style:italic">{forecast_narrative}</div>' if forecast_narrative else ""}
  </div>
</div>

<!-- Footer -->
<div class="footer-note">
  Bu rapor AI CFO sistemi tarafından otomatik üretilmiştir. Yatırım tavsiyesi değildir.
  Yukarıdaki yorum metinleri raporun üretildiği çalıştırmaya aittir ({report_day}); metinlerde geçen nakit ömrü,
  {STORED_LABEL} söylenir; güncel nakit radarındaki değer farklı olabilir.
  Lütfen kararlarınız için yetkili mali müşavirinize danışın.
</div>

</body>
</html>"""


def generate_executive_report(
    dashboard: dict[str, Any],
    company_name: str = "Şirket",
    period: str | None = None,
    live_runway: dict[str, Any] | None = None,
) -> bytes:
    """
    Generate a board-ready executive report PDF.

    Args:
        dashboard:    Dashboard JSON data (from report_agent output)
        company_name: Company name for header
        period:       Period label e.g. "2024-Q1" (auto-detected if None)
        live_runway:  the company's measured runway block (`company_runway`, the radar's own) when the caller has the
                      database; the page then states that figure and says the report's own, if it differs

    Returns:
        PDF bytes
    """
    from app.services.pdf import PDFRenderError

    try:
        from weasyprint import HTML

        from app.services.pdf_fetch import deny_fetcher
    except (ImportError, OSError) as exc:
        # OSError, not ImportError, is what a missing Pango/GObject raises —
        # it slipped past and became an unhandled 500 (plan v7 §P0 / W3).
        raise PDFRenderError(f"PDF motoru (WeasyPrint) kullanılamıyor: {exc}") from exc

    if not period:
        # Try to detect period from transactions
        cf = dashboard.get("cashflow") or {}
        series = cf.get("monthly_series") or []
        if series:
            months = sorted(m["month"] for m in series)
            period = f"{months[0]} – {months[-1]}"
        else:
            period = business_month()

    generated_at = datetime.now(UTC).strftime("%d.%m.%Y %H:%M UTC")

    html_content = _build_html(
        dashboard=dashboard,
        company_name=company_name,
        period=period,
        generated_at=generated_at,
        live_runway=live_runway,
    )

    try:
        pdf_bytes = HTML(string=html_content, url_fetcher=deny_fetcher()).write_pdf()
        logger.info("Executive report PDF generated: %d bytes", len(pdf_bytes))
        return pdf_bytes
    except Exception as exc:
        logger.exception("WeasyPrint failed to generate executive report")
        raise PDFRenderError(f"PDF üretilemedi: {exc}") from exc
