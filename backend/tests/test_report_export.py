"""The report workbook: Turkish for a Turkish company, one currency mark per amount, no zero for what is unknown, a time
on the company's calendar with its zone, and no cell the spreadsheet could run. Every file is opened with openpyxl."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import openpyxl
import pytest

from app.core.currency_totals import CONFIRMED, SINGLE_UNCONFIRMED
from app.services.exporters import ExcelReportExporter, cell_text
from app.services.report_labels import LABELS

ISTANBUL = ZoneInfo("Europe/Istanbul")
WHEN = datetime(2026, 12, 15, 18, 6, tzinfo=ISTANBUL)


def _pnl(**over: Any) -> dict[str, Any]:
    base = {
        "computed": True, "currency": "USD", "base_state": SINGLE_UNCONFIRMED, "revenue": 16_150_000, "cogs": 0,
        "gross_profit": 16_150_000, "gross_margin": 1.0, "total_opex": 7_368_200, "net_income": 8_781_800, "net_margin": 0.5437,
        "narrative": "Kısa yorum.", "other_currencies": [],
    }
    return {**base, **over}


def _cash(**over: Any) -> dict[str, Any]:
    base = {
        "computed": True, "currency": "USD", "operating": 8_781_800, "operating_in": 16_150_000, "operating_out": 7_368_200,
        "investing": 0, "financing": 0, "net_change": 8_781_800,
        "monthly_series": [{"month": "2026-09", "in": 5_520_000, "out": 1_816_000, "net": 3_704_000}], "other_currencies": [],
    }
    return {**base, **over}


_FORECAST = {"scenarios": {"base": {"label": "Baz", "description": "Sabit seyir.", "months": [
    {"month": "2026-12", "in": 4_469_250, "out": 2_172_611, "net": 2_296_639}]}}}


def _export(tmp_path: Any, pnl: dict[str, Any] | None = None, cash: dict[str, Any] | None = None, **kw: Any) -> openpyxl.Workbook:
    path = str(tmp_path / "r.xlsx")
    ExcelReportExporter().export(pnl or _pnl(), cash or _cash(), _FORECAST, path, generated_at=WHEN, **kw)
    return openpyxl.load_workbook(path)


def _texts(wb: openpyxl.Workbook) -> list[str]:
    return [str(c.value) for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str)]


def test_a_turkish_company_gets_a_turkish_workbook(tmp_path):
    wb = _export(tmp_path, locale="tr-TR")
    assert wb.sheetnames == ["Gelir Tablosu", "Nakit Akışı", "Tahmin"]
    english = {v for k, v in LABELS["en"].items() if v != LABELS["tr"][k]}
    leaked = [t for t in _texts(wb) if t.strip() in {e.strip() for e in english}]
    assert leaked == []
    assert [c.value for c in wb["Gelir Tablosu"][1]] == ["Kalem", "Tutar (USD)", "Not"]


def test_an_english_company_gets_english_labels(tmp_path):
    wb = _export(tmp_path, locale="en-US")
    assert wb.sheetnames == ["Profit & Loss", "Cash Flow", "Forecast"]
    assert [c.value for c in wb["Profit & Loss"][1]][:2] == ["Line item", "Amount (USD)"]


def test_no_locale_is_turkish(tmp_path):
    assert _export(tmp_path).sheetnames[0] == "Gelir Tablosu"


def test_amounts_are_numbers_and_the_currency_is_marked_once(tmp_path):
    wb = _export(tmp_path, locale="tr-TR")
    pnl = wb["Gelir Tablosu"]
    revenue = next(r for r in pnl.iter_rows(min_row=2) if r[0].value == "Brüt gelir")
    assert revenue[1].value == pytest.approx(161_500.0) and revenue[1].number_format == "#,##0.00"
    assert "USD" in pnl["B1"].value
    # the mark is in the column header only: no amount cell is a text that repeats it
    assert not [t for t in _texts(wb) if re.search(r"\d[\d.,]*\s*(USD|TRY|EUR)\b", t)]


def test_the_currency_is_the_figures_own_never_a_default(tmp_path):
    wb = _export(tmp_path, _pnl(currency="EUR"), _cash(currency="EUR"), locale="tr-TR")
    assert "EUR" in wb["Gelir Tablosu"]["B1"].value and "USD" not in " ".join(_texts(wb))
    forecast_header = next(r for r in wb["Tahmin"].iter_rows() if r[0].value == "Ay")
    assert forecast_header[1].value == "Nakit girişi (EUR)"


def test_an_unconfirmed_currency_is_said_in_so_many_words(tmp_path):
    said = [t for t in _texts(_export(tmp_path, locale="tr-TR")) if t.startswith("Para birimi onaylanmadı")]
    assert said and "(USD)" in said[0] and "çevrilmedi" in said[0]
    confirmed = _export(tmp_path, _pnl(base_state=CONFIRMED), locale="tr-TR")
    assert not [t for t in _texts(confirmed) if t.startswith("Para birimi onaylanmadı")]


def test_what_cannot_be_computed_is_blank_with_a_reason_never_zero(tmp_path):
    wb = _export(tmp_path, locale="tr-TR")
    rows = {r[0].value: r for r in wb["Gelir Tablosu"].iter_rows(min_row=2) if r[0].value}
    for label in ("Satışların maliyeti (SMM)", "Brüt kâr", "Brüt marj (%)"):
        assert rows[label][1].value is None, label
        assert rows[label][2].value.startswith("hesaplanamadı: satış maliyeti olarak sınıflanmış gider satırı yok"), label
    assert rows["Faaliyet giderleri"][1].value == pytest.approx(-73_682.0)
    assert rows["Net kâr"][1].value == pytest.approx(87_818.0)
    assert rows["Net marj (%)"][1].value == pytest.approx(54.37)


def test_a_known_cost_of_goods_gives_the_gross_figures(tmp_path):
    wb = _export(tmp_path, _pnl(cogs=5_000_000, gross_profit=11_150_000, gross_margin=0.6904), locale="tr-TR")
    rows = {r[0].value: r for r in wb["Gelir Tablosu"].iter_rows(min_row=2) if r[0].value}
    assert rows["Brüt kâr"][1].value == pytest.approx(111_500.0) and rows["Brüt marj (%)"][1].value == pytest.approx(69.04)


def test_nothing_computed_lists_no_zeros(tmp_path):
    pnl = _pnl(computed=False, not_computed_reason="Gelir tablosu hesaplanmadı: satır yok.", revenue=0, total_opex=0, net_income=0)
    rows = list(_export(tmp_path, pnl, locale="tr-TR")["Gelir Tablosu"].iter_rows(min_row=2, max_row=8))
    assert [r[1].value for r in rows] == [None] * 7
    assert all(r[2].value == "hesaplanamadı: Gelir tablosu hesaplanmadı: satır yok." for r in rows)


def test_a_missing_key_is_not_a_zero(tmp_path):
    pnl = {"computed": True, "currency": "TRY", "revenue": 100_000, "cogs": 0, "net_margin": 0.1}
    rows = {r[0].value: r for r in _export(tmp_path, pnl, locale="tr-TR")["Gelir Tablosu"].iter_rows(min_row=2) if r[0].value}
    assert rows["Faaliyet giderleri"][1].value is None and "hesaplanamadı" in rows["Faaliyet giderleri"][2].value
    assert rows["Net kâr"][1].value is None


def test_the_time_is_istanbul_with_its_zone_stated(tmp_path):
    texts = _texts(_export(tmp_path, locale="tr-TR"))
    assert "Oluşturulma: 15.12.2026 18:06" in texts
    assert "Saat dilimi: Europe/Istanbul (UTC+03:00)" in texts


def test_the_default_time_is_the_business_clock_not_utc(tmp_path):
    # tests start the clock at 2026-11-25 10:00 UTC = 13:00 in Istanbul
    path = str(tmp_path / "d.xlsx")
    ExcelReportExporter().export(_pnl(), _cash(), _FORECAST, path, locale="tr-TR")
    stamp = next(t for t in _texts(openpyxl.load_workbook(path)) if t.startswith("Oluşturulma:"))
    assert re.fullmatch(r"Oluşturulma: 25\.11\.2026 13:\d\d", stamp)


@pytest.mark.parametrize("hostile", ["=HYPERLINK(\"http://x\",\"a\")", "+cmd|' /C calc'!A0", "-2+3", "@SUM(1+1)", "\tx", "\rx"])
def test_a_hostile_text_is_never_a_formula(tmp_path, hostile):
    wb = _export(tmp_path, _pnl(narrative=hostile, currency_note=hostile), locale="tr-TR")
    cells = [c for ws in wb for row in ws.iter_rows() for c in row if c.value is not None]
    assert all(c.data_type != "f" for c in cells)
    written = [c.value for c in cells if isinstance(c.value, str)]
    assert "'" + hostile in written                  # the quote prefix, then the text as it came: shown, never run
    assert hostile not in written
    assert cell_text(hostile) == "'" + hostile


def test_every_label_has_a_turkish_value():
    assert set(LABELS["tr"]) == set(LABELS["en"])
    allowed_same = {"net"}        # a label that reads the same in both languages must be listed here, deliberately
    for key, tr in LABELS["tr"].items():
        assert tr.strip(), key
        assert tr != LABELS["en"][key] or key in allowed_same, key


def test_the_report_agent_passes_the_organisations_locale(tmp_path, monkeypatch):
    import asyncio

    from app.agents import report_agent

    async def locale(_org: Any) -> str:
        return "en-US"

    monkeypatch.setattr(report_agent, "_org_locale", locale)
    monkeypatch.setattr(report_agent, "get_settings", lambda: type("S", (), {"storage_local_path": str(tmp_path)})())
    state = {"pnl": _pnl(), "cashflow": _cash(), "forecast": _FORECAST, "job_id": "j1", "org_id": "o1"}
    result = asyncio.run(report_agent.run_report(state, report_agent.AgentRunConfig()))  # type: ignore[arg-type]
    assert result.ok, result.detail
    assert openpyxl.load_workbook(result.patch["report_paths"]["xlsx"]).sheetnames[0] == "Profit & Loss"


def test_the_dashboard_json_says_null_for_what_was_not_computed():
    from app.services.exporters import DashboardExporter

    out = DashboardExporter.build_dashboard_dict({"currency": "TRY"}, {}, {})
    assert out["summary"]["revenue_cents"] is None and out["summary"]["gross_margin_pct"] is None
    assert out["pnl"]["operating_expenses"] is None and out["cashflow"]["operating"] is None
    assert out["forecast"]["scenarios"]["base"]["label"] is None     # no English default label is invented
