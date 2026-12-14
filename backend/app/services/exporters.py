"""
Report Exporters — Single Responsibility (SRP) & Open/Closed (OCP) Principles.

Extracts report rendering from agent orchestration:
- ExcelReportExporter: Builds formatted openpyxl workbooks with financial styling.
- DashboardExporter: Builds normalized frontend JSON structures.
"""
from __future__ import annotations

import os
from typing import Any

from app.core.currency_totals import NOT_COMPUTED_TEXT, fmt_amount
from app.core.financial import cents_to_amount
from app.core.interfaces import IReportExporter


def _fmt(cents: float, currency: str | None = None) -> str:
    """Format integer cents into an amount labelled with the figures' own currency (bare when none is stated)."""
    return fmt_amount(cents_to_amount(cents), currency, 2)


def _col(title: str, currency: str | None) -> str:
    return f"{title} ({currency})" if currency else title


def _runway_view(forecast: dict[str, Any]) -> Any:
    from app.services.runway_display import runway_for_display

    return runway_for_display(forecast)


def _runway_text(forecast: dict[str, Any]) -> str:
    """The runway with its basis, said as this report's own figure as of the day it is built."""
    from app.core.clock import business_today
    from app.services.runway_display import as_stored

    return as_stored(_runway_view(forecast).text(), business_today().isoformat())


class ExcelReportExporter(IReportExporter):
    """Generates styled Excel (.xlsx) financial workbooks."""

    format_name: str = "excel"

    def export(
        self,
        pnl: dict[str, Any],
        cashflow: dict[str, Any],
        forecast: dict[str, Any],
        output_path: str,
        **kwargs: Any,
    ) -> str:
        """Render multi-sheet financial report to an .xlsx file."""
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        wb = openpyxl.Workbook()
        # The workbook's currency is the one the figures were computed in, never assumed: bare when none is stated.
        cur = pnl.get("currency") or cashflow.get("currency")

        header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True, size=11)
        subheader_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")

        # ── Sheet 1: P&L ──────────────────────────────────────────────────────────
        ws_pnl = wb.active
        ws_pnl.title = "Profit & Loss"
        # The workbook's currency is the one the figures were computed in (`pnl["currency"]`), never assumed.
        ws_pnl.append(["Line Item", _col("Amount", cur)])
        for cell in ws_pnl[1]:
            cell.fill = header_fill
            cell.font = header_font

        pnl_rows = [
            ("Gross Revenue", pnl.get("revenue", 0)),
            ("COGS", -pnl.get("cogs", 0)),
            ("Gross Profit", pnl.get("gross_profit", 0)),
            ("Operating Expenses", -pnl.get("operating_expenses", 0)),
            ("Net Income", pnl.get("net_income", 0)),
            ("Gross Margin (%)", pnl.get("gross_margin_pct", 0.0)),
            ("Net Margin (%)", pnl.get("net_margin_pct", 0.0)),
        ]
        if pnl.get("computed") is False:  # nothing was added up: the sheet says so instead of listing zeros
            pnl_rows = [(label, NOT_COMPUTED_TEXT) for label, _ in pnl_rows]
        for label, value in pnl_rows:
            if "Margin" in label and isinstance(value, (int, float)):
                ws_pnl.append([label, round(value, 2)])
            else:
                ws_pnl.append([label, _fmt(int(value), cur) if isinstance(value, (int, float)) else value])

        ws_pnl.column_dimensions["A"].width = 35
        ws_pnl.column_dimensions["B"].width = 18

        # What the figures leave out (other currencies, an unconfirmed company currency), in words.
        if pnl.get("currency_note"):
            ws_pnl.append([])
            ws_pnl.append([pnl["currency_note"]])
            ws_pnl.cell(row=ws_pnl.max_row, column=1).alignment = Alignment(wrap_text=True)

        if pnl.get("narrative"):
            ws_pnl.append([])
            ws_pnl.append(["CFO Commentary"])
            ws_pnl.cell(row=ws_pnl.max_row, column=1).font = Font(bold=True)
            ws_pnl.append([pnl["narrative"]])
            ws_pnl.cell(row=ws_pnl.max_row, column=1).alignment = Alignment(wrap_text=True)
            ws_pnl.row_dimensions[ws_pnl.max_row].height = 80

        # ── Sheet 2: Cash Flow ────────────────────────────────────────────────────
        ws_cf = wb.create_sheet("Cash Flow")
        ws_cf.append(["Activity", _col("Amount", cur)])
        for cell in ws_cf[1]:
            cell.fill = header_fill
            cell.font = header_font

        cf_rows = [
            ("Operating Cash Flow", cashflow.get("operating", 0)),
            ("  Cash Inflows", cashflow.get("operating_in", 0)),
            ("  Cash Outflows", -cashflow.get("operating_out", 0)),
            ("Investing Cash Flow", cashflow.get("investing", 0)),
            ("Financing Cash Flow", cashflow.get("financing", 0)),
            ("Net Cash Change", cashflow.get("net_change", 0)),
        ]
        if cashflow.get("computed") is False:  # no cash movement: the sheet says so instead of listing zeros
            cf_rows = [(label, NOT_COMPUTED_TEXT) for label, _ in cf_rows]
        for label, value in cf_rows:
            ws_cf.append([label, _fmt(int(value), cur) if isinstance(value, (int, float)) else value])

        ws_cf.append([])
        ws_cf.append(["Monthly Cash Flow"])
        ws_cf.cell(row=ws_cf.max_row, column=1).font = Font(bold=True)
        ws_cf.append([_col("Month", None), _col("Cash In", cur), _col("Cash Out", cur), _col("Net", cur)])
        for cell in ws_cf[ws_cf.max_row]:
            cell.fill = subheader_fill

        for entry in cashflow.get("monthly_series", []):
            ws_cf.append([
                entry["month"],
                _fmt(entry["in"], cur),
                _fmt(entry["out"], cur),
                _fmt(entry["net"], cur),
            ])

        ws_cf.column_dimensions["A"].width = 30
        for col in ["B", "C", "D"]:
            ws_cf.column_dimensions[col].width = 16

        # ── Sheet 3: Forecast ─────────────────────────────────────────────────────
        ws_fc = wb.create_sheet("Forecast")
        ws_fc.append(["12-Month Financial Forecast"])
        ws_fc.cell(row=1, column=1).font = Font(bold=True, size=13)
        ws_fc.append([])

        for scenario in forecast.get("scenarios", {}).values():
            ws_fc.append([scenario["label"], scenario.get("description", "")])
            ws_fc.cell(row=ws_fc.max_row, column=1).font = Font(bold=True)
            ws_fc.append([_col("Month", None), _col("Cash In", cur), _col("Cash Out", cur), _col("Net", cur)])
            for cell in ws_fc[ws_fc.max_row]:
                cell.fill = header_fill
                cell.font = header_font
            for entry in scenario.get("months", []):
                ws_fc.append([
                    entry["month"],
                    _fmt(entry["in"], cur),
                    _fmt(entry["out"], cur),
                    _fmt(entry["net"], cur),
                ])
            ws_fc.append([])

        ws_fc.column_dimensions["A"].width = 25
        for col in ["B", "C", "D"]:
            ws_fc.column_dimensions[col].width = 16

        wb.save(output_path)
        return output_path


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
        base_scenario = forecast.get("scenarios", {}).get("base", {})
        growth_scenario = forecast.get("scenarios", {}).get("growth", {})
        recession_scenario = forecast.get("scenarios", {}).get("recession", {})

        return {
            "summary": {
                "revenue_cents": pnl.get("revenue", 0),
                "revenue_formatted": _fmt(pnl.get("revenue", 0), pnl.get("currency")),
                "net_income_cents": pnl.get("net_income", 0),
                "net_income_formatted": _fmt(pnl.get("net_income", 0), pnl.get("currency")),
                "gross_margin_pct": pnl.get("gross_margin_pct", 0.0),
                "net_margin_pct": pnl.get("net_margin_pct", 0.0),
                "operating_cashflow_cents": cashflow.get("operating", 0),
                "operating_cashflow_formatted": _fmt(cashflow.get("operating", 0), cashflow.get("currency") or pnl.get("currency")),
                "burn_rate_monthly_cents": forecast.get("burn_rate_monthly", 0),
                "runway_months": _runway_view(forecast).months if _runway_view(forecast).months is not None else "N/A",
                "runway_text": _runway_text(forecast),
                "total_alerts": len(alerts or []),
                "critical_alerts": sum(1 for a in (alerts or []) if a.get("severity") == "critical"),
                "total_anomalies": len(anomalies or []),
            },
            "pnl": {
                "revenue": pnl.get("revenue", 0),
                "cogs": pnl.get("cogs", 0),
                "gross_profit": pnl.get("gross_profit", 0),
                "operating_expenses": pnl.get("operating_expenses", 0),
                "net_income": pnl.get("net_income", 0),
                "gross_margin_pct": pnl.get("gross_margin_pct", 0.0),
                "net_margin_pct": pnl.get("net_margin_pct", 0.0),
                "breakdown": pnl.get("breakdown", {}),
                "narrative": pnl.get("narrative", ""),
            },
            "cashflow": {
                "operating": cashflow.get("operating", 0),
                "investing": cashflow.get("investing", 0),
                "financing": cashflow.get("financing", 0),
                "net_change": cashflow.get("net_change", 0),
                "monthly_series": cashflow.get("monthly_series", []),
                "narrative": cashflow.get("narrative", ""),
            },
            "forecast": {
                "burn_rate_monthly": forecast.get("burn_rate_monthly", 0),
                "runway_months": _runway_view(forecast).months if _runway_view(forecast).months is not None else "N/A",
                "runway_text": _runway_text(forecast),
                "scenarios": {
                    "base": {
                        "label": base_scenario.get("label", "Base Case"),
                        "series": base_scenario.get("months", []),
                    },
                    "growth": {
                        "label": growth_scenario.get("label", "Growth (+15%)"),
                        "series": growth_scenario.get("months", []),
                    },
                    "recession": {
                        "label": recession_scenario.get("label", "Recession (-20%)"),
                        "series": recession_scenario.get("months", []),
                    },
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
