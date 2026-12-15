"""The words of the financial report workbook, in the organisation's language.

One language per file. The language is the organisation's stored locale (`organizations.locale`, read with
`mail_text.locale_of`: "en…" is English, anything else, "tr-TR" included, is Turkish), the same setting the screens and the
e-mails follow. The backend has no message tree of its own (the screens' words live in `frontend/src/lib/i18n`), so the
report keeps ONE small table here; `tests/test_report_labels.py` fails when a label has no Turkish value, when the two
languages disagree on their keys, and when a Turkish workbook still carries an English label.

A value that could not be computed is never written as a number: its cell stays empty and the line beside it says
"hesaplanamadı: <neden>" (`not_computed`).
"""
from __future__ import annotations

from app.services.mail_text import EN, TR, locale_of

LABELS: dict[str, dict[str, str]] = {
    TR: {
        "sheet_pnl": "Gelir Tablosu", "sheet_cashflow": "Nakit Akışı", "sheet_forecast": "Tahmin",
        "line_item": "Kalem", "amount": "Tutar", "note": "Not", "activity": "Hareket", "month": "Ay",
        "cash_in": "Nakit girişi", "cash_out": "Nakit çıkışı", "net": "Net",
        "revenue": "Brüt gelir", "cogs": "Satışların maliyeti (SMM)", "gross_profit": "Brüt kâr",
        "opex": "Faaliyet giderleri", "net_income": "Net kâr", "gross_margin": "Brüt marj (%)", "net_margin": "Net marj (%)",
        "operating": "İşletme faaliyetlerinden nakit akışı", "inflows": "  Nakit girişleri", "outflows": "  Nakit çıkışları",
        "investing": "Yatırım faaliyetlerinden nakit akışı", "financing": "Finansman faaliyetlerinden nakit akışı",
        "net_change": "Net nakit değişimi", "monthly": "Aylık nakit akışı",
        "forecast_title": "12 aylık nakit tahmini", "commentary": "CFO yorumu",
        "not_computed": "hesaplanamadı",
        "why_no_rows": "bu dönemde ana para biriminde gelir ya da gider satırı yok",
        "why_cogs": "satış maliyeti olarak sınıflanmış gider satırı yok",
        "why_no_revenue": "gelir yok, oran tanımsız",
        "why_missing": "bu değer analizde üretilmemiş",
        "currency_unconfirmed": "Para birimi onaylanmadı",
        "currency_unconfirmed_detail": "tutarlar verideki kendi para birimiyle ({code}) gösterilir; başka bir para birimine çevrilmedi.",
        "generated": "Oluşturulma", "zone": "Saat dilimi",
    },
    EN: {
        "sheet_pnl": "Profit & Loss", "sheet_cashflow": "Cash Flow", "sheet_forecast": "Forecast",
        "line_item": "Line item", "amount": "Amount", "note": "Note", "activity": "Activity", "month": "Month",
        "cash_in": "Cash in", "cash_out": "Cash out", "net": "Net",
        "revenue": "Gross revenue", "cogs": "Cost of goods sold (COGS)", "gross_profit": "Gross profit",
        "opex": "Operating expenses", "net_income": "Net income", "gross_margin": "Gross margin (%)", "net_margin": "Net margin (%)",
        "operating": "Operating cash flow", "inflows": "  Cash inflows", "outflows": "  Cash outflows",
        "investing": "Investing cash flow", "financing": "Financing cash flow",
        "net_change": "Net cash change", "monthly": "Monthly cash flow",
        "forecast_title": "12-month cash forecast", "commentary": "CFO commentary",
        "not_computed": "not computed",
        "why_no_rows": "no revenue or expense rows in the base currency for this period",
        "why_cogs": "no expense row is classified as cost of goods sold",
        "why_no_revenue": "there is no revenue, so the ratio is undefined",
        "why_missing": "the analysis did not produce this value",
        "currency_unconfirmed": "Currency not confirmed",
        "currency_unconfirmed_detail": "amounts are shown in the currency the data states ({code}); nothing was converted.",
        "generated": "Generated", "zone": "Time zone",
    },
}


def labels(raw_locale: str | None) -> dict[str, str]:
    """The label table of the organisation's language (`raw_locale` is the stored locale, e.g. "tr-TR")."""
    return LABELS[locale_of(raw_locale)]


def not_computed(table: dict[str, str], reason_key_or_text: str) -> str:
    """`hesaplanamadı: <neden>`: a reason is a label key (a fixed reason) or the sentence the analysis itself gave."""
    return f"{table['not_computed']}: {table.get(reason_key_or_text, reason_key_or_text)}"
