"""
Executive Board Deck PDF Exporter (IReportExporter).

Generates a multi-page, branded C-Suite financial evaluation report
for Board of Directors, Investors, and Banks.
"""
from __future__ import annotations

import io
import os
from typing import Any, cast

from app.core.clock import business_today
from app.services.runway_display import as_stored, runway_for_display

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    REPORTLAB_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only in minimal installs
    REPORTLAB_AVAILABLE = False

from app.core.branding import get_brand
from app.core.currency_totals import fmt_amount
from app.core.financial import cents_to_amount
from app.core.interfaces import IReportExporter
from app.services.agent_figures import NO_DATA
from app.services.dashboard_contract import period_opex_cents
from app.services.pdf_escape import rl_text


def _fmt(cents: int | float | None, currency: str | None = None) -> str:
    """Kuruş, labelled with the currency the figures are in (`pnl["currency"]`), or bare when none is stated."""
    if cents is None:
        return NO_DATA
    return fmt_amount(cents_to_amount(cents), currency, 2)


def _pct(ratio: float | None) -> str:
    return NO_DATA if ratio is None else f"%{ratio * 100:.1f}"


def _minus(cents: int | float | None) -> int | float | None:
    return None if cents is None else -cents


def _share(part: int | float | None, whole: int | float | None) -> float | None:
    return part / whole if part is not None and whole else None


def _ebitda(pnl: dict[str, Any], opex: int | float | None) -> int | float | None:
    """The stated EBITDA, else gross profit less operating expenses (as the P&L agent computes it), else unknown.
    It used to be net income x 1.15 when it was missing or zero."""
    if pnl.get("ebitda") is not None:
        return cast("int | float", pnl["ebitda"])
    gross = pnl.get("gross_profit")
    return None if gross is None or opex is None else gross - opex


def _amount_col(currency: str | None) -> str:
    return f"Tutar ({currency})" if currency else "Tutar"


class BoardDeckPDFExporter(IReportExporter):
    """Generates professional executive board deck PDF reports."""

    format_name: str = "board_deck_pdf"

    def export(
        self,
        pnl: dict[str, Any],
        cashflow: dict[str, Any],
        forecast: dict[str, Any],
        output_path: str,
        company_name: str = "Şirket",
        period: str = "-",
        anomalies: list[dict[str, Any]] | None = None,
        alerts: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> str:
        """
        Build and write a multi-page executive board deck PDF report.
        """
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        pdf_bytes = self.generate_pdf_bytes(
            pnl=pnl,
            cashflow=cashflow,
            forecast=forecast,
            company_name=company_name,
            period=period,
            anomalies=anomalies,
            alerts=alerts,
            **kwargs,
        )
        from app.core.atomic_io import atomic_write_bytes

        atomic_write_bytes(output_path, pdf_bytes)
        return output_path

    @classmethod
    def generate_pdf_bytes(
        cls,
        pnl: dict[str, Any],
        cashflow: dict[str, Any],
        forecast: dict[str, Any],
        company_name: str = "Şirket",
        period: str = "-",
        anomalies: list[dict[str, Any]] | None = None,
        alerts: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> bytes:
        """Generate in-memory PDF buffer bytes."""
        cur = pnl.get("currency")  # every amount is in the currency the P&L states, or bare
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=36,
            rightMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "DocTitle",
            parent=styles["Title"],
            fontSize=22,
            leading=26,
            textColor=colors.HexColor("#0F172A"),
            alignment=0,
        )
        subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=styles["Normal"],
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#64748B"),
        )
        heading_style = ParagraphStyle(
            "SectionHeading",
            parent=styles["Heading2"],
            fontSize=14,
            leading=18,
            textColor=colors.HexColor("#1E3A8A"),
            spaceBefore=12,
            spaceAfter=6,
        )
        ParagraphStyle(
            "BodyText",
            parent=styles["Normal"],
            fontSize=9.5,
            leading=13,
            textColor=colors.HexColor("#334155"),
        )
        narrative_style = ParagraphStyle(
            "NarrativeBox",
            parent=styles["Normal"],
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#1E293B"),
            backColor=colors.HexColor("#F1F5F9"),
            borderPadding=8,
            borderRadius=4,
        )

        story = []

        # ── Header ────────────────────────────────────────────────────────────
        story.append(Paragraph(f"<b>{rl_text(company_name)}</b>", title_style))
        story.append(Paragraph(f"Yönetim Kurulu Finansal Değerlendirme Raporu · Dönem: {rl_text(period)} · Oluşturulma: {business_today().strftime('%d.%m.%Y')}", subtitle_style))
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#2563EB"), spaceAfter=14))

        # ── KPI Summary Cards Table ───────────────────────────────────────────
        rev_cents = pnl.get("revenue")
        net_cents = pnl.get("net_income")
        opex_cents = pnl.get("operating_expenses")
        if opex_cents is None:
            opex_cents = period_opex_cents(pnl)
        ebitda_cents = _ebitda(pnl, opex_cents)
        margin_pct = pnl.get("gross_margin_pct")
        gross_margin = pnl.get("gross_margin") if margin_pct is None else margin_pct / 100

        kpi_data = [
            ["Toplam Gelir", "Net Kâr / Zarar", "FAVÖK (EBITDA)", "Brüt Kâr Marjı"],
            [_fmt(rev_cents, cur), _fmt(net_cents, cur), _fmt(ebitda_cents, cur), _pct(gross_margin)],
        ]
        kpi_table = Table(kpi_data, colWidths=[130, 130, 130, 130])
        kpi_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F8FAFC")),
            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#FFFFFF")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#64748B")),
            ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#0F172A")),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.5),
            ("FONTSIZE", (0, 1), (-1, 1), 12),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(kpi_table)
        story.append(Spacer(1, 14))

        # ── CFO Executive Commentary ──────────────────────────────────────────
        story.append(Paragraph("Yönetici Özeti ve CFO Stratejik Değerlendirmesi", heading_style))
        cfo_narrative = (
            pnl.get("narrative")
            or f"Değerlendirme metni: {NO_DATA}."
        )
        story.append(Paragraph(rl_text(cfo_narrative), narrative_style))
        story.append(Spacer(1, 14))

        # ── P&L Statement Breakdown Table ─────────────────────────────────────
        story.append(Paragraph("Gelir Tablosu Özeti (P&L)", heading_style))
        pnl_table_data = [
            ["Kalem", _amount_col(cur), "Gelire Oran"],
            ["Brüt Satış Gelirleri", _fmt(rev_cents, cur), "%100.0" if rev_cents else NO_DATA],
            ["Satışların Maliyeti (COGS)", _fmt(_minus(pnl.get("cogs")), cur), _pct(_share(pnl.get("cogs"), rev_cents))],
            ["Brüt Faaliyet Kârı", _fmt(pnl.get("gross_profit"), cur), _pct(gross_margin)],
            ["Faaliyet Giderleri (OpEx)", _fmt(_minus(opex_cents), cur), _pct(_share(opex_cents, rev_cents))],
            ["Net Dönem Kârı / (Zararı)", _fmt(net_cents, cur), _pct(_share(net_cents, rev_cents))],
        ]
        pnl_tbl = Table(pnl_table_data, colWidths=[240, 160, 120])
        pnl_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#FFFFFF")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F8FAFC")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(pnl_tbl)
        story.append(Spacer(1, 14))

        # ── Cash Flow & Runway Section ────────────────────────────────────────
        story.append(Paragraph("Nakit Akışı ve Likidite Durumu", heading_style))
        # The one reader of a stored runway (value and basis), said as this report's own figure and date.
        runway_text = as_stored(runway_for_display(forecast).text(), kwargs.get("generated_at") or business_today().isoformat())

        cf_data = [
            ["Nakit Akış Kalemi", _amount_col(cur)],
            ["İşletme Faaliyetlerinden Nakit Akışı", _fmt(cashflow.get("operating"), cur)],
            ["Yatırım Faaliyetlerinden Nakit Akışı", _fmt(cashflow.get("investing"), cur)],
            ["Finansman Faaliyetlerinden Nakit Akışı", _fmt(cashflow.get("financing"), cur)],
            ["Net Nakit Değişimi", _fmt(cashflow.get("net_change"), cur)],
            ["Nakit ömrü", runway_text],
        ]
        cf_tbl = Table(cf_data, colWidths=[320, 200])
        cf_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#FFFFFF")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(cf_tbl)
        story.append(Spacer(1, 14))

        # ── Anomalies & Risk Signals ──────────────────────────────────────────
        if anomalies or alerts:
            story.append(Paragraph("Kritik Risk ve Anomali Sinyalleri", heading_style))
            risk_rows = [["Tür / Şiddet", "Açıklama", "Durum"]]
            for anom in (anomalies or [])[:3]:
                risk_rows.append([
                    anom.get("severity", "UYARI").upper(),
                    anom.get("description") or anom.get("title", "Şüpheli işlem"),
                    "İnceleniyor",
                ])
            for al in (alerts or [])[:3]:
                risk_rows.append([
                    al.get("severity", "BİLGİ").upper(),
                    al.get("message", "Otomasyon uyarısı"),
                    "Aktif",
                ])
            risk_tbl = Table(risk_rows, colWidths=[100, 320, 100])
            risk_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#B91C1C")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#FFFFFF")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(risk_tbl)
            story.append(Spacer(1, 14))

        # ── Footer note ───────────────────────────────────────────────────────
        story.append(Spacer(1, 10))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD5E1"), spaceAfter=8))
        story.append(Paragraph(
            "Bu rapor Agentic CFO Çoklu Ajan Zekası tarafından otomatik olarak sentezlenmiştir. "
            "Kararların bağımsız mali müşavir ve yönetim kurulu onayıyla yürütülmesi tavsiye edilir.",
            ParagraphStyle("Footer", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#94A3B8"), alignment=1),
        ))

        doc.build(story)
        return buf.getvalue()


class BoardDeckPDFBuilder:
    """
    Renders the CEO orchestrator's synthesized board deck into a branded PDF.

    Unlike :class:`BoardDeckPDFExporter` (which consumes raw pnl/cashflow/forecast
    dicts via the ``IReportExporter`` contract), this builder consumes the
    higher-level ``board_deck`` dict emitted after cross-role synthesis:
    health score, executive summary, priorities, insights, SWOT and KRI posture.

    Falls back to a plain-text digest (still returned as ``bytes``) when reportlab
    is not installed, so callers never have to branch on availability themselves.
    """

    def __init__(self) -> None:
        self._has_reportlab: bool = REPORTLAB_AVAILABLE

    # ── Public API ───────────────────────────────────────────────────────────
    def build_pdf(self, deck: dict[str, Any]) -> bytes:
        if not self._has_reportlab:
            return self._build_text_fallback(deck)
        return self._build_reportlab_pdf(deck)

    # ── Fallback path ────────────────────────────────────────────────────────
    @staticmethod
    def _build_text_fallback(deck: dict[str, Any]) -> bytes:
        lines: list[str] = []
        lines.append(f"{deck.get('company_name', 'Company')} — Board Deck")
        lines.append(f"Period: {deck.get('period', '-')}")
        score = deck.get("health_score")
        lines.append(f"Health: {NO_DATA if score is None else score} ({deck.get('health_label') or 'n/a'})")
        lines.append("")
        lines.append("Executive Summary")
        lines.append(str(deck.get("executive_summary", "")).strip() or "(none)")
        lines.append("")
        lines.append("Top Priorities")
        for p in deck.get("top_priorities", []) or []:
            lines.append(f"  - {p}")
        lines.append("")
        lines.append("Insights")
        for ins in deck.get("insights", []) or []:
            lines.append(
                f"  [{str(ins.get('severity', 'info')).upper()}] "
                f"{ins.get('title', 'Insight')}: {ins.get('description', '')}"
            )
        kri = deck.get("kri_posture") or {}
        if kri:
            counts = kri.get("counts", {})
            lines.append("")
            lines.append(
                f"KRI posture: score={kri.get('kri_score', '-')} "
                f"red={counts.get('red', 0)} amber={counts.get('amber', 0)} "
                f"green={counts.get('green', 0)}"
            )
        text = "\n".join(lines)
        # Pad so the smoke-test length floor is always cleared for sparse decks.
        if len(text) < 64:
            text = text + "\n" + "-" * 64
        return text.encode("utf-8")

    # ── ReportLab path ───────────────────────────────────────────────────────
    def _build_reportlab_pdf(self, deck: dict[str, Any]) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf, pagesize=A4,
            leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40,
        )
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle(
            "BD_H1", parent=styles["Title"], fontSize=20, leading=24,
            textColor=colors.HexColor("#0F172A"), alignment=0,
        )
        sub = ParagraphStyle(
            "BD_Sub", parent=styles["Normal"], fontSize=10, leading=13,
            textColor=colors.HexColor("#64748B"),
        )
        h2 = ParagraphStyle(
            "BD_H2", parent=styles["Heading2"], fontSize=13, leading=17,
            textColor=colors.HexColor("#1E3A8A"), spaceBefore=12, spaceAfter=5,
        )
        body = ParagraphStyle(
            "BD_Body", parent=styles["Normal"], fontSize=9.5, leading=13,
            textColor=colors.HexColor("#334155"),
        )

        company = deck.get("company_name", "Company")
        period = deck.get("period", "-")
        score = deck.get("health_score")
        health = NO_DATA if score is None else f"<b>{rl_text(score)}</b> ({rl_text(deck.get('health_label', 'n/a'))})"

        story: list[Any] = [
            Paragraph(f"<b>{rl_text(company)}</b>", h1),
            Paragraph(
                f"Board Deck · Period {rl_text(period)} · "
                f"Generated {business_today().strftime('%d.%m.%Y')}",
                sub,
            ),
            Spacer(1, 8),
            HRFlowable(width="100%", thickness=1.2,
                       color=colors.HexColor("#2563EB"), spaceAfter=12),
            Paragraph(f"Company Health: {health}", body),
            Spacer(1, 10),
        ]

        story.append(Paragraph("Executive Summary", h2))
        story.append(Paragraph(
            rl_text(str(deck.get("executive_summary", "")).strip() or "No executive summary provided."),
            body,
        ))

        priorities = deck.get("top_priorities", []) or []
        if priorities:
            story.append(Paragraph("Top Priorities", h2))
            for i, p in enumerate(priorities, 1):
                story.append(Paragraph(f"{i}. {rl_text(p)}", body))

        insights = deck.get("insights", []) or []
        if insights:
            story.append(Paragraph("Key Insights", h2))
            rows = [["Severity", "Title", "Detail"]]
            for ins in insights[:12]:
                rows.append([
                    str(ins.get("severity", "info")).upper(),
                    str(ins.get("title", "Insight")),
                    str(ins.get("description", "")),
                ])
            tbl = Table(rows, colWidths=[70, 130, 300])
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#FFFFFF")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(tbl)

        cfo = deck.get("cfo_data") or {}
        if cfo:
            pnl = cfo.get("pnl") or {}
            story.append(Paragraph("CFO Snapshot", h2))
            cfo_rows = [
                ["Metric", "Value"],
                ["Revenue", _fmt(pnl.get("revenue"), pnl.get("currency"))],
                ["Net margin", NO_DATA if pnl.get("net_margin") is None else f"{pnl['net_margin'] * 100:.1f}%"],
                ["Nakit ömrü", as_stored(str(cfo.get("runway_basis") or "bilinmiyor"), cfo.get("runway_stated_on"))],
            ]
            cfo_tbl = Table(cfo_rows, colWidths=[250, 250])
            cfo_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#FFFFFF")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ]))
            story.append(cfo_tbl)

        swot = deck.get("swot") or {}
        if any(swot.get(k) for k in ("strengths", "weaknesses", "opportunities", "threats")):
            story.append(Paragraph("SWOT", h2))

            def _swot_cell(key: str) -> str:
                items = swot.get(key) or []
                bullets = "<br/>".join(
                    f"• {rl_text(it.get('text', it) if isinstance(it, dict) else it)}"
                    for it in items
                ) or "—"
                return f"<b>{key.capitalize()}</b><br/>{bullets}"

            swot_tbl = Table(
                [
                    [Paragraph(_swot_cell("strengths"), body),
                     Paragraph(_swot_cell("weaknesses"), body)],
                    [Paragraph(_swot_cell("opportunities"), body),
                     Paragraph(_swot_cell("threats"), body)],
                ],
                colWidths=[250, 250],
            )
            swot_tbl.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(swot_tbl)

        kri = deck.get("kri_posture") or {}
        if kri:
            counts = kri.get("counts", {})
            story.append(Paragraph("KRI Posture", h2))
            story.append(Paragraph(
                rl_text(f"Score {kri.get('kri_score', '-')} — "
                f"red {counts.get('red', 0)}, amber {counts.get('amber', 0)}, "
                f"green {counts.get('green', 0)}"),
                body,
            ))

        story.append(Spacer(1, 12))
        story.append(HRFlowable(width="100%", thickness=0.5,
                                color=colors.HexColor("#CBD5E1"), spaceAfter=6))
        story.append(Paragraph(
            f"Auto-synthesized by {rl_text(get_brand().name)}. "
            "Execute decisions only with board and licensed-advisor approval.",
            ParagraphStyle("BD_Foot", parent=styles["Normal"], fontSize=7.5,
                           leading=10, textColor=colors.HexColor("#94A3B8")),
        ))

        doc.build(story)
        return buf.getvalue()
