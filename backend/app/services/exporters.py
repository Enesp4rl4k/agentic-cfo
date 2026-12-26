"""
Report Exporters — Single Responsibility (SRP) & Open/Closed (OCP) Principles.

Extracts report rendering from agent orchestration:
- ExcelReportExporter: Builds formatted openpyxl workbooks with financial styling.
- DashboardExporter: Builds normalized frontend JSON structures.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any

from app.core.clock import business_now
from app.core.currency_totals import AMBIGUOUS, SINGLE_UNCONFIRMED, currency_note, fmt_amount
from app.core.financial import cents_to_amount
from app.core.interfaces import IReportExporter
from app.services.dashboard_contract import period_opex_cents
from app.services.report_labels import labels, not_computed


def _fmt(cents: float, currency: str | None = None) -> str:
    """Format integer cents into an amount labelled with the figures' own currency (bare when none is stated)."""
    return fmt_amount(cents_to_amount(cents), currency, 2)


def _runway_view(forecast: dict[str, Any]) -> Any:
    from app.services.runway_display import runway_for_display

    return runway_for_display(forecast)


def _runway_text(forecast: dict[str, Any]) -> str:
    """The runway with its basis, said as this report's own figure as of the day it is built."""
    from app.core.clock import business_today
    from app.services.runway_display import as_stored

    return as_stored(_runway_view(forecast).text(), business_today().isoformat())


_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_MONEY_FORMAT = "#,##0.00"
_MAX_CELL = 32_000


def cell_text(value: Any) -> str:
    """The text a cell may hold: control characters removed, length capped, and a text that begins like a formula
    (`=`, `+`, `-`, `@`, tab, CR: a narrative or a note that a model or a file wrote) carries the quote prefix, so a
    spreadsheet shows the characters and never runs them. Every string this workbook writes goes through here."""
    text = _CONTROL.sub("", "" if value is None else str(value))[:_MAX_CELL]
    return "'" + text if text.startswith(_FORMULA_STARTS) else text


def _major(cents: Any) -> float | None:
    """Kuruş as an amount in major units: a real number (formatted by the cell), None when there is none."""
    return None if cents is None else float(cents_to_amount(cents))


def _stamp(moment: datetime, table: dict[str, str]) -> list[str]:
    """When the file was made, on the company's calendar with its zone said (never UTC shown as local time)."""
    tz = moment.tzinfo
    zone = getattr(tz, "key", None) or str(tz)
    offset = moment.strftime("%z")
    return [f"{table['generated']}: {moment:%d.%m.%Y %H:%M}", f"{table['zone']}: {zone} (UTC{offset[:3]}:{offset[3:]})"]


class _Sheet:
    """One worksheet being written: header fills, text through `cell_text`, amounts as numbers."""

    def __init__(self, ws: Any, styles: dict[str, Any]) -> None:
        self.ws, self.styles = ws, styles

    def header(self, cells: list[str], fill: str = "header") -> None:
        self.ws.append([cell_text(c) for c in cells])
        for cell in self.ws[self.ws.max_row]:
            cell.fill = self.styles[fill]
            if fill == "header":
                cell.font = self.styles["header_font"]

    def line(self, cells: list[Any], money: tuple[int, ...] = (), pct: tuple[int, ...] = ()) -> None:
        self.ws.append([cell_text(c) if isinstance(c, str) else c for c in cells])
        for i in money + pct:
            self.ws.cell(row=self.ws.max_row, column=i + 1).number_format = _MONEY_FORMAT

    def text(self, value: str, bold: bool = False, wrap: bool = False, height: int | None = None) -> None:
        from openpyxl.styles import Alignment, Font

        self.ws.append([cell_text(value)])
        cell = self.ws.cell(row=self.ws.max_row, column=1)
        if bold:
            cell.font = Font(bold=True)
        if wrap:
            cell.alignment = Alignment(wrap_text=True)
        if height:
            self.ws.row_dimensions[self.ws.max_row].height = height

    def blank(self) -> None:
        self.ws.append([])


def _series(ws: _Sheet, t: dict[str, str], cur: str | None, entries: list[dict[str, Any]], fill: str = "header") -> None:
    """A month-by-month table: month, cash in, cash out, net (numbers; the currency is marked once, in the headers)."""
    ws.header([t["month"], _col(t["cash_in"], cur), _col(t["cash_out"], cur), _col(t["net"], cur)], fill=fill)
    for entry in entries:
        ws.line([entry["month"], _major(entry["in"]), _major(entry["out"]), _major(entry["net"])], money=(1, 2, 3))


def _col(title: str, currency: str | None) -> str:
    return f"{title} ({currency})" if currency else title


def _pnl_lines(pnl: dict[str, Any], t: dict[str, str]) -> list[tuple[str, float | None, bool, str]]:
    """(label, value, is a percentage, note). A value that cannot be computed has no number: its note says why."""
    keys = ("revenue", "cogs", "gross_profit", "opex", "net_income", "gross_margin", "net_margin")
    pct = {"gross_margin", "net_margin"}
    if pnl.get("computed") is False:      # nothing was added up: every line says so instead of listing zeros
        why = not_computed(t, pnl.get("not_computed_reason") or "why_no_rows")
        return [(t[k], None, k in pct, why) for k in keys]
    revenue, cogs, opex, net = pnl.get("revenue"), pnl.get("cogs"), period_opex_cents(pnl), pnl.get("net_income")
    cogs_known = bool(cogs)               # no row classified as cost of goods: a zero there is "unknown", not a result
    ratio_ok = bool(revenue)
    gross = pnl.get("gross_profit") if cogs_known else None
    values: dict[str, tuple[float | None, str]] = {
        "revenue": (_major(revenue), "why_missing" if revenue is None else ""),
        "cogs": (_major(-cogs) if cogs_known else None, "why_cogs"),
        "gross_profit": (_major(gross), "why_cogs"),
        "opex": (_major(None if opex is None else -opex), "why_missing"),
        "net_income": (_major(net), "why_missing"),
        "gross_margin": (_ratio(pnl.get("gross_margin")) if cogs_known and ratio_ok else None, "why_cogs" if not cogs_known else "why_no_revenue"),
        "net_margin": (_ratio(pnl.get("net_margin")) if ratio_ok else None, "why_no_revenue"),
    }
    return [(t[k], v, k in pct, "" if v is not None else not_computed(t, why)) for k, (v, why) in values.items()]


def _ratio(value: Any) -> float | None:
    return None if value is None else round(float(value) * 100, 2)


def _currency_lines(pnl: dict[str, Any], cur: str | None, kind: str, t: dict[str, str]) -> list[str]:
    """What the figures leave out: an unconfirmed company currency (said first, in so many words), then other currencies."""
    lines: list[str] = []
    if pnl.get("base_state") in (SINGLE_UNCONFIRMED, AMBIGUOUS):
        lines.append(f"{t['currency_unconfirmed']}: " + t["currency_unconfirmed_detail"].format(code=cur or "?"))
    if cur and (extra := currency_note(cur, pnl.get("other_currencies"), kind, None)):
        lines.append(extra)
    return lines


class ExcelReportExporter(IReportExporter):
    """Generates styled Excel (.xlsx) financial workbooks, in the organisation's language and the figures' own currency."""

    format_name: str = "excel"

    def export(
        self,
        pnl: dict[str, Any],
        cashflow: dict[str, Any],
        forecast: dict[str, Any],
        output_path: str,
        **kwargs: Any,
    ) -> str:
        """Render the multi-sheet financial report to an .xlsx file.

        `locale` (the organisation's stored locale) picks the language; `generated_at` is the moment the file is made
        (the business clock when not given). The currency is the one the figures were computed in, never assumed.
        """
        import openpyxl
        from openpyxl.styles import Font, PatternFill

        t = labels(kwargs.get("locale"))
        moment = kwargs.get("generated_at") or business_now()
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        wb = openpyxl.Workbook()
        cur = pnl.get("currency") or cashflow.get("currency")
        styles = {
            "header": PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid"),
            "header_font": Font(color="FFFFFF", bold=True, size=11),
            "sub": PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid"),
        }

        ws = _Sheet(wb.active, styles)
        ws.ws.title = t["sheet_pnl"]
        ws.header([t["line_item"], _col(t["amount"], cur), t["note"]])
        for label, value, is_pct, note in _pnl_lines(pnl, t):
            ws.line([label, value, note], pct=(1,) if is_pct else (), money=() if is_pct else (1,))
        for width, col in ((38, "A"), (18, "B"), (60, "C")):
            ws.ws.column_dimensions[col].width = width
        ws.blank()
        for line in _currency_lines(pnl, cur, "profit", t):
            ws.text(line, wrap=True, height=45)
        if pnl.get("narrative"):
            ws.blank()
            ws.text(t["commentary"], bold=True)
            ws.text(str(pnl["narrative"]), wrap=True, height=80)
        ws.blank()
        for line in _stamp(moment, t):
            ws.text(line)

        self._cashflow_sheet(wb.create_sheet(t["sheet_cashflow"]), styles, cashflow, cur, t)
        self._forecast_sheet(wb.create_sheet(t["sheet_forecast"]), styles, forecast, cur, t)
        wb.save(output_path)
        return output_path

    @staticmethod
    def _cashflow_sheet(sheet: Any, styles: dict[str, Any], cashflow: dict[str, Any], cur: str | None, t: dict[str, str]) -> None:
        ws = _Sheet(sheet, styles)
        ws.header([t["activity"], _col(t["amount"], cur), t["note"]])
        rows = (("operating", "operating"), ("inflows", "operating_in"), ("outflows", "operating_out"),
                ("investing", "investing"), ("financing", "financing"), ("net_change", "net_change"))
        computed = cashflow.get("computed") is not False
        for label, key in rows:
            raw = cashflow.get(key)
            if key == "operating_out" and raw is not None:
                raw = -raw
            if not computed or raw is None:
                why = not_computed(t, (cashflow.get("not_computed_reason") if not computed else None) or "why_missing")
                ws.line([t[label], None, why], money=(1,))
            else:
                ws.line([t[label], _major(raw), ""], money=(1,))
        ws.blank()
        ws.text(t["monthly"], bold=True)
        _series(ws, t, cur, cashflow.get("monthly_series") or [], fill="sub")
        ws.blank()
        for line in _currency_lines(cashflow, cur, "cash", t):
            ws.text(line, wrap=True, height=45)
        sheet.column_dimensions["A"].width = 38
        for col in ("B", "C", "D"):
            sheet.column_dimensions[col].width = 18

    @staticmethod
    def _forecast_sheet(sheet: Any, styles: dict[str, Any], forecast: dict[str, Any], cur: str | None, t: dict[str, str]) -> None:
        from openpyxl.styles import Font

        ws = _Sheet(sheet, styles)
        ws.text(t["forecast_title"])
        sheet.cell(row=1, column=1).font = Font(bold=True, size=13)
        ws.blank()
        for scenario in (forecast.get("scenarios") or {}).values():
            ws.line([scenario.get("label", ""), scenario.get("description", "")])
            sheet.cell(row=sheet.max_row, column=1).font = Font(bold=True)
            if scenario.get("computed") is False:
                ws.text(not_computed(t, scenario.get("not_computed_reason") or "why_no_rows"))
                ws.blank()
                continue
            _series(ws, t, cur, scenario.get("months") or [])
            ws.blank()
        sheet.column_dimensions["A"].width = 28
        for col in ("B", "C", "D"):
            sheet.column_dimensions[col].width = 18


class DashboardExporter(IReportExporter):
    """Generates normalized JSON structures for the CFO dashboard."""

    format_name: str = "dashboard_json"

    def export(
        self,
        pnl: dict[str, Any],
        cashflow: dict[str, Any],
        forecast: dict[str, Any],
        output_path: str,
        **kwargs: Any,
    ) -> str:
        """Render JSON dashboard to file."""
        data = self.build_dashboard_dict(pnl, cashflow, forecast, **kwargs)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        # All-or-nothing: a crash mid-dump must not publish a truncated
        # dashboard for the reader to parse.
        from app.core.atomic_io import atomic_write_json

        atomic_write_json(output_path, data, indent=2)
        return output_path

    @staticmethod
    def build_dashboard_dict(
        pnl: dict[str, Any],
        cashflow: dict[str, Any],
        forecast: dict[str, Any],
        anomalies: list[dict[str, Any]] | None = None,
        alerts: list[dict[str, Any]] | None = None,
        narrative: str = "",
        budget: dict[str, Any] | None = None,
        multi_period: dict[str, Any] | None = None,
        tax: dict[str, Any] | None = None,
        org_id: str | None = None,
    ) -> dict[str, Any]:
        """Pure transformer creating standard dashboard dictionary."""
        scenarios = forecast.get("scenarios", {})
        base_scenario, growth_scenario, recession_scenario = (scenarios.get(k, {}) for k in ("base", "growth", "recession"))
        # A figure the analysis did not produce is null, never a zero or a 0% margin (`tests/test_agents/test_not_computed_is_null.py`).
        revenue, net_income, operating = pnl.get("revenue"), pnl.get("net_income"), cashflow.get("operating")
        gross_margin, net_margin = _ratio(pnl.get("gross_margin")), _ratio(pnl.get("net_margin"))

        return {
            "summary": {
                "revenue_cents": revenue,
                "revenue_formatted": None if revenue is None else _fmt(revenue, pnl.get("currency")),
                "net_income_cents": net_income,
                "net_income_formatted": None if net_income is None else _fmt(net_income, pnl.get("currency")),
                "gross_margin_pct": gross_margin,
                "net_margin_pct": net_margin,
                "operating_cashflow_cents": operating,
                "operating_cashflow_formatted": None if operating is None else _fmt(operating, cashflow.get("currency") or pnl.get("currency")),
                "burn_rate_monthly_cents": forecast.get("burn_rate_monthly"),
                "runway_months": _runway_view(forecast).months if _runway_view(forecast).months is not None else "N/A",
                "runway_text": _runway_text(forecast),
                "total_alerts": len(alerts or []),
                "critical_alerts": sum(1 for a in (alerts or []) if a.get("severity") == "critical"),
                "total_anomalies": len(anomalies or []),
            },
            "pnl": {
                "revenue": revenue,
                "cogs": pnl.get("cogs"),
                "gross_profit": pnl.get("gross_profit"),
                "operating_expenses": period_opex_cents(pnl),
                "net_income": net_income,
                "gross_margin_pct": gross_margin,
                "net_margin_pct": net_margin,
                "breakdown": pnl.get("breakdown", {}),
                "narrative": pnl.get("narrative", ""),
            },
            "cashflow": {
                "operating": operating,
                "investing": cashflow.get("investing"),
                "financing": cashflow.get("financing"),
                "net_change": cashflow.get("net_change"),
                "monthly_series": cashflow.get("monthly_series", []),
                "narrative": cashflow.get("narrative", ""),
            },
            "forecast": {
                "burn_rate_monthly": forecast.get("burn_rate_monthly"),
                "runway_months": _runway_view(forecast).months if _runway_view(forecast).months is not None else "N/A",
                "runway_text": _runway_text(forecast),
                "scenarios": {
                    "base": {"label": base_scenario.get("label"), "series": base_scenario.get("months", [])},
                    "growth": {"label": growth_scenario.get("label"), "series": growth_scenario.get("months", [])},
                    "recession": {"label": recession_scenario.get("label"), "series": recession_scenario.get("months", [])},
                },
                "narrative": forecast.get("narrative", ""),
            },
            "anomalies": anomalies or [],
            "alerts": alerts or [],
            "budget": budget,
            "multi_period": multi_period,
            "tax": tax,
            "executive_narrative": narrative,
            "meta": {
                "org_id": org_id,
                "version": "2.0",
            },
        }
