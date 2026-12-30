"""
PDFEngine — WeasyPrint tabanlı HTML → PDF dönüştürücü (Sprint M2)

Architecture
------------
- Jinja2 HTML şablonları → WeasyPrint → PDF bytes
- Türkçe karakter desteği (UTF-8 + embedded font)
- Report types: cfo_summary, board_deck, executive_brief, compliance_cert

Graceful degradation
--------------------
- WeasyPrint not installed → ReportLab fallback (plain text PDF)
- Jinja2 not installed → string format fallback

Usage
-----
    engine = PDFEngine()
    pdf_bytes = await engine.render("cfo_summary", context_dict)
    # Returns bytes ready to stream as response
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC
from typing import Any

from app.core.branding import get_brand
from app.core.currency_totals import fmt_compact
from app.services.dashboard_contract import period_opex
from app.services.runway_display import STORED_LABEL, runway_statement, stored_when

logger = logging.getLogger(__name__)

# ── HTML Templates ─────────────────────────────────────────────────────────────

_CFO_SUMMARY_TEMPLATE = """
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: Arial, sans-serif; font-size: 12px; color: #1a1a2e; margin: 40px; }
  .cover { text-align: center; padding: 80px 0; border-bottom: 3px solid #2563eb; }
  .cover h1 { font-size: 28px; color: #2563eb; margin-bottom: 8px; }
  .cover .subtitle { font-size: 16px; color: #666; }
  .cover .meta { margin-top: 40px; font-size: 11px; color: #999; }
  .section { page-break-inside: avoid; margin-top: 30px; }
  .section h2 { font-size: 16px; color: #2563eb; border-bottom: 1px solid #e4e4e7; padding-bottom: 6px; }
  .kpi-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-top: 12px; }
  .kpi-card { background: #f4f4f5; border-radius: 8px; padding: 12px; }
  .kpi-card .label { font-size: 10px; color: #71717a; }
  .kpi-card .value { font-size: 18px; font-weight: bold; color: #1a1a2e; }
  .alert-list { margin-top: 8px; }
  .alert-item { padding: 6px 10px; margin: 4px 0; border-radius: 4px; font-size: 11px; }
  .alert-critical { background: #fee2e2; color: #991b1b; }
  .alert-warning  { background: #fef3c7; color: #92400e; }
  .alert-info     { background: #dbeafe; color: #1e40af; }
  .narrative { font-style: italic; color: #555; font-size: 11px; line-height: 1.6; margin-top: 8px; }
  .recommendation { padding: 6px 12px; margin: 4px 0; background: #f0fdf4; border-left: 3px solid #22c55e; font-size: 11px; }
  .footer { text-align: center; font-size: 9px; color: #aaa; margin-top: 40px; border-top: 1px solid #e4e4e7; padding-top: 12px; }
  table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 11px; }
  th { background: #2563eb; color: white; padding: 6px 8px; text-align: left; }
  td { padding: 5px 8px; border-bottom: 1px solid #e4e4e7; }
  tr:nth-child(even) td { background: #f9fafb; }
  @page { size: A4; margin: 2cm; }
</style>
</head>
<body>

<!-- Cover -->
<div class="cover">
  <div style="font-size:48px; color:#2563eb;">📊</div>
  <h1>CFO Yönetici Raporu</h1>
  <div class="subtitle">{{ company_name or "Şirket" }}</div>
  <div class="meta">
    Dönem: {{ period or "Güncel" }} &nbsp;|&nbsp;
    Hazırlayan: {{ brand_name }} &nbsp;|&nbsp;
    {{ generated_at }}
  </div>
</div>

<!-- Executive Summary -->
<div class="section">
  <h2>Yönetici Özeti</h2>
  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="label">Toplam Gelir</div>
      <div class="value">{{ revenue }}</div>
    </div>
    <div class="kpi-card">
      <div class="label">Net Marj</div>
      <div class="value">{{ net_margin }}</div>
    </div>
    <div class="kpi-card">
      <div class="label">Nakit Pisti</div>
      <div class="value">{{ runway }}</div>
    </div>
    <div class="kpi-card">
      <div class="label">FAVÖK</div>
      <div class="value">{{ ebitda }}</div>
    </div>
    <div class="kpi-card">
      <div class="label">Nakit Akışı</div>
      <div class="value">{{ cash_flow }}</div>
    </div>
    <div class="kpi-card">
      <div class="label">Risk Seviyesi</div>
      <div class="value">{{ risk_level }}</div>
    </div>
  </div>
</div>

{% if alerts %}
<!-- Alerts -->
<div class="section">
  <h2>Kritik Uyarılar</h2>
  <div class="alert-list">
    {% for alert in alerts[:5] %}
    <div class="alert-{{ alert.level or 'warning' }}">⚠ {{ alert.message }}</div>
    {% endfor %}
  </div>
</div>
{% endif %}

{% if pnl %}
<!-- P&L Summary -->
<div class="section">
  <h2>Kar & Zarar Özeti</h2>
  {% if pnl.narrative %}
  <div class="narrative">{{ pnl.narrative }}</div>
  <div class="narrative">{{ stored_text_note }}</div>
  {% endif %}
  <table>
    <tr><th>Metrik</th><th>Değer</th><th>Değerlendirme</th></tr>
    <tr><td>Gelir</td><td>{{ pnl.revenue or "—" }}</td><td>{{ pnl.revenue_verdict or "—" }}</td></tr>
    <tr><td>Brüt Kar</td><td>{{ pnl.gross_profit or "—" }}</td><td>{{ pnl.gross_margin_str or "—" }}</td></tr>
    <tr><td>Giderler</td><td>{{ pnl.opex or "—" }}</td><td>—</td></tr>
    <tr><td>Net Kar</td><td>{{ pnl.net_income or "—" }}</td><td>{{ pnl.net_margin_str or "—" }}</td></tr>
  </table>
</div>
{% endif %}

{% if forecast %}
<!-- Forecast -->
<div class="section">
  <h2>Nakit Akışı Tahmini</h2>
  {% if forecast.narrative %}
  <div class="narrative">{{ forecast.narrative }}</div>
  <div class="narrative">{{ stored_text_note }}</div>
  {% endif %}
</div>
{% endif %}

{% if anomalies %}
<!-- Anomalies -->
<div class="section">
  <h2>Anomali Tespiti</h2>
  <table>
    <tr><th>Tür</th><th>Seviye</th><th>Açıklama</th></tr>
    {% for a in anomalies[:10] %}
    <tr>
      <td>{{ a.anomaly_type or "—" }}</td>
      <td>{{ a.severity or "—" }}</td>
      <td>{{ a.description or "—" }}</td>
    </tr>
    {% endfor %}
  </table>
</div>
{% endif %}

{% if recommendations %}
<!-- Recommendations -->
<div class="section">
  <h2>Öneriler</h2>
  {% for rec in recommendations[:5] %}
  <div class="recommendation">{{ loop.index }}. {{ rec }}</div>
  {% endfor %}
</div>
{% endif %}

<div class="footer">
  Bu rapor {{ brand_name }} tarafından otomatik olarak üretilmiştir. &nbsp;|&nbsp; {{ generated_at }} &nbsp;|&nbsp;
  Gizlilik seviyesi: Ticari Sır
</div>

</body>
</html>
"""

_EXECUTIVE_BRIEF_TEMPLATE = """
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<style>
  body { font-family: Arial, sans-serif; font-size: 13px; color: #1a1a2e; margin: 30px; }
  h1 { font-size: 22px; color: #2563eb; }
  .kpi-row { display: flex; gap: 20px; margin: 16px 0; }
  .kpi { flex: 1; background: #f4f4f5; padding: 10px; border-radius: 6px; }
  .kpi .val { font-size: 20px; font-weight: bold; }
  .alert { background: #fee2e2; padding: 8px; border-radius: 4px; margin: 4px 0; font-size: 11px; }
  .rec { padding: 6px; border-left: 3px solid #2563eb; margin: 4px 0; font-size: 11px; }
  @page { size: A4; margin: 2cm; }
</style>
</head>
<body>
<h1>Yönetici Özeti — {{ company_name or "Şirket" }}</h1>
<p style="color:#666;">{{ period or "Güncel Dönem" }} &nbsp;|&nbsp; {{ generated_at }}</p>

<div class="kpi-row">
  <div class="kpi"><div class="label">Gelir</div><div class="val">{{ revenue }}</div></div>
  <div class="kpi"><div class="label">Net Marj</div><div class="val">{{ net_margin }}</div></div>
  <div class="kpi"><div class="label">Nakit Pisti</div><div class="val">{{ runway }}</div></div>
</div>

{% for alert in alerts[:3] %}<div class="alert">⚠ {{ alert.message }}</div>{% endfor %}
{% for rec in recommendations[:3] %}<div class="rec">→ {{ rec }}</div>{% endfor %}

<p style="font-size:9px;color:#aaa;margin-top:30px;">{{ brand_name }} &nbsp;|&nbsp; {{ generated_at }}</p>
</body>
</html>
"""


# ── PDF Engine ────────────────────────────────────────────────────────────────

class PDFRenderError(RuntimeError):
    """The report could not be rendered. Never answered with a stand-in PDF."""


class PDFEngine:
    """
    HTML → PDF engine using WeasyPrint.
    Falls back to simple text rendering if WeasyPrint unavailable.
    """

    async def render(
        self,
        template_name: str,
        context: dict[str, Any],
    ) -> bytes:
        """
        Render a PDF from a named template + context dict.

        Args:
            template_name: "cfo_summary" | "executive_brief"
            context:       Template variables

        Returns:
            PDF bytes
        """
        return await self.render_html(self._render_html(template_name, context))

    async def render_html(self, html: str) -> bytes:
        """Render ready HTML to PDF off the event loop."""
        return await asyncio.to_thread(self._html_to_pdf, html)

    def _render_html(self, template_name: str, context: dict[str, Any]) -> str:
        """Render HTML from template + context using Jinja2."""
        template_map = {
            "cfo_summary":    _CFO_SUMMARY_TEMPLATE,
            "executive_brief": _EXECUTIVE_BRIEF_TEMPLATE,
        }

        template_str = template_map.get(template_name, _EXECUTIVE_BRIEF_TEMPLATE)

        # Templates never name the product directly — one env change renames
        # every report footer.
        context = {"brand_name": get_brand().name, **context}

        try:
            from jinja2 import Template
            # autoescape: a company name or an alert message is text, never markup.
            tmpl = Template(template_str, autoescape=True)
            return tmpl.render(**context)
        except ImportError as exc:
            raise PDFRenderError("PDF şablon motoru (Jinja2) kurulu değil.") from exc
        except Exception as exc:
            # This returned a page holding only the company name, served as the
            # report with a 200: someone downloading their board report got a
            # title and nothing else, and nothing said why.
            logger.error("Template render failed: %s", exc)
            raise PDFRenderError(f"Rapor şablonu doldurulamadı: {exc}") from exc

    def _html_to_pdf(self, html: str) -> bytes:
        """Convert HTML to PDF bytes using WeasyPrint (sync, run in executor).

        A failure raises. It used to return a stand-in: a page reading
        "WeasyPrint yüklü değil" (even when it was installed and had failed on
        this report), or a blank page — delivered with a 200 as the report.
        """
        try:
            from weasyprint import HTML

            from app.services.pdf_fetch import deny_fetcher
        except (ImportError, OSError) as exc:
            # OSError: the package is there but its system libraries (Pango,
            # GObject) are not — importing it fails before any rendering.
            raise PDFRenderError(
                "PDF motoru (WeasyPrint) bu sunucuda çalışmıyor: paket ya da sistem kütüphaneleri eksik."
            ) from exc
        try:
            return HTML(string=html, url_fetcher=deny_fetcher()).write_pdf()  # type: ignore[no-any-return]
        except Exception as exc:
            logger.error("WeasyPrint render failed: %s", exc)
            raise PDFRenderError(f"PDF oluşturulamadı: {exc}") from exc


# ── Context builders from CFO result ─────────────────────────────────────────

def build_cfo_summary_context(
    dashboard_json: dict[str, Any],
    company_name:   str = "",
    period:         str = "",
    live_runway:    dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build template context from CFO pipeline result dashboard JSON.

    `live_runway` is the company's measured runway block (the radar's own). With it the page states that figure; without
    it the page states this report's own figure, labelled with the report's date (`runway_display.runway_statement`).
    """
    from datetime import datetime

    pnl      = dashboard_json.get("pnl") or {}
    cashflow = dashboard_json.get("cashflow") or {}
    forecast = dashboard_json.get("forecast") or {}
    alerts   = dashboard_json.get("alerts") or []
    anomalies = dashboard_json.get("anomalies") or []

    cur = pnl.get("currency")  # the currency the P&L states; bare when it states none

    def fmt_money(val: Any) -> str:
        if val is None: return "—"
        try:
            return fmt_compact(float(val), cur)
        except Exception:
            return str(val)

    def fmt_pct(val: Any) -> str:
        if val is None: return "—"
        try:
            return f"{float(val)*100:.1f}%"
        except Exception:
            return str(val)

    statement = runway_statement(forecast, dashboard_json.get("generated_at"), live_runway)

    recommendations = forecast.get("recommendations") or pnl.get("recommendations") or []

    return {
        "company_name":   company_name,
        "period":         period,
        "generated_at":   datetime.now(UTC).strftime("%d.%m.%Y %H:%M UTC"),
        "revenue":        fmt_money(pnl.get("revenue")),
        "net_margin":     fmt_pct(pnl.get("net_margin")),
        "net_margin_str": fmt_pct(pnl.get("net_margin")),
        "gross_margin_str": fmt_pct(pnl.get("gross_margin")),
        "ebitda":         fmt_money(pnl.get("ebitda")),
        "cash_flow":      fmt_money(cashflow.get("operating")),
        "runway":         statement.headline + (f" · {statement.stored_note}" if statement.stored_note else ""),
        "risk_level":     "Kritik" if any(a.get("level") == "critical" for a in alerts) else "Normal",
        "alerts":         alerts,
        "anomalies":      anomalies,
        "pnl":            {
            "narrative":  pnl.get("narrative"),
            "revenue":    fmt_money(pnl.get("revenue")),
            "gross_profit": fmt_money(pnl.get("gross_profit")),
            "opex":       fmt_money(period_opex(pnl)),
            "net_income": fmt_money(pnl.get("net_income")),
        },
        "forecast":       {"narrative": forecast.get("narrative")},
        # The comment texts are the run's own; a runway they state is that run's figure, not the radar's.
        "stored_text_note": f"Yorum metni {stored_when(dashboard_json.get('generated_at'))} çalıştırmasına aittir; "
                            f"içindeki nakit ömrü {STORED_LABEL} söylenir, güncel nakit radarındaki değer farklı olabilir.",
        "recommendations": recommendations if isinstance(recommendations, list) else [],
    }
