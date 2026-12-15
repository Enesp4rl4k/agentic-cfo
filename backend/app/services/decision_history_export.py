"""The decision history as a CSV or an Excel file: the filtered rows, the frozen shown text and the later facts with dates.

Written by the server (`openpyxl.Workbook()`, never a load of someone else's file). Every text cell is made inert:
a cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading apostrophe, so a counterparty
named `=HYPERLINK(...)` is read as the text it is, in Excel and in a CSV opened by one. Free-text notes (`reason`) and
the snapshots' contact-like keys are NOT exported (`decision_history.clean_snapshot`).

Amounts are written in their own currency, one column apart; nothing is added across currencies.
"""
from __future__ import annotations

import csv
import io
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from openpyxl import Workbook

from app.core.clock import business_tz
from app.services.decision_history import KNOWN, NOT_TRACKED
from app.services.decision_history_labels import FACT_LABELS, KIND_LABELS, OUTCOME_LABELS

HEADERS = (
    "Tarih", "Kim", "Tür", "Karar", "Karşı taraf / konu", "Yön", "Tutar", "Para birimi", "Önce", "Sonra",
    "O an gösterilen", "Sonucu belli mi", "Sonra olanlar", "Karar no",
)
_DIRECTION = {"receivable": "Alacak", "payable": "Borç"}
_STATE = {KNOWN: "Evet", NOT_TRACKED: "Bu tür için izlenmiyor"}
UNDETERMINED_TEXT = "Henüz belli değil"
NO_RECORD = "kayıt yok"
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
NOT_A_MEASURE = "Bu sayılar bir başarı ölçüsü değildir: karar ile sonradan olan arasında neden-sonuç iddiası yoktur."


def safe_text(value: Any) -> str:
    """Text that no spreadsheet will evaluate."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def tr_money(cents: int) -> str:
    """`1250050` -> `12.500,50` (integer cents in, Turkish writing out)."""
    whole, frac = divmod(abs(int(cents)), 100)
    return f"{'-' if cents < 0 else ''}{whole:,}".replace(",", ".") + f",{frac:02d}"


def _snapshot_text(snapshot: Mapping[str, Any] | None) -> str:
    if not snapshot:
        return ""
    parts = []
    for key, value in snapshot.items():
        if value is None or isinstance(value, dict | list):
            continue
        shown = tr_money(value) if str(key).endswith(("_cents", "_kurus")) and isinstance(value, int) else value
        parts.append(f"{key}: {shown}")
    return "; ".join(parts)


def _fact_text(fact: Mapping[str, Any]) -> str:
    parts = [fact["on"], FACT_LABELS.get(fact["type"], fact["type"])]
    if fact["amount_cents"] is not None:
        parts.append(f"{tr_money(fact['amount_cents'])} {fact['currency'] or ''}".rstrip())
    if fact["to_date"]:
        parts.append(f"(tarih: {fact['to_date']})")
    return " ".join(parts)


def _who(row: Mapping[str, Any], names: Mapping[str, str]) -> str:
    if row["decided_via"] == "rule":
        return f"Yerleşik kural {row['rule_id']}"
    if row["decided_via"] == "system":
        return "Sistem"
    return names.get(row["decided_by"] or "", "Bilinmeyen üye")


def _later(row: Mapping[str, Any]) -> str:
    if row["facts"]:
        return " | ".join(_fact_text(f) for f in row["facts"])
    return "" if row["state"] == NOT_TRACKED else UNDETERMINED_TEXT


def export_cells(row: Mapping[str, Any], names: Mapping[str, str]) -> list[Any]:
    """One row of the file, in the order of `HEADERS`. The amount is a number (cents / 100), text cells are inert."""
    s = row["subject"]
    cents = s["amount_cents"]
    return [
        row["decided_at"].astimezone(business_tz()).strftime("%Y-%m-%d %H:%M"), safe_text(_who(row, names)),
        safe_text(KIND_LABELS.get(row["kind"], row["kind"])), safe_text(OUTCOME_LABELS.get(row["outcome"], row["outcome"])),
        safe_text(s["counterparty"] or s["title"] or ""), _DIRECTION.get(s["direction"] or "", ""),
        None if cents is None else Decimal(cents) / 100, s["currency"] or "",
        safe_text(_snapshot_text(row["before"])), safe_text(_snapshot_text(row["after"])),
        safe_text(row["shown_text"] or NO_RECORD), _STATE.get(row["state"], UNDETERMINED_TEXT),
        safe_text(_later(row)), row["id"],
    ]


def build_csv(rows: list[dict[str, Any]], names: Mapping[str, str]) -> bytes:
    """UTF-8 with a byte-order mark, so Excel reads the Turkish letters; comma-separated and quoted as `csv` writes."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(HEADERS)
    for row in rows:
        cells = export_cells(row, names)
        cells[6] = "" if cells[6] is None else f"{cells[6]:.2f}"
        writer.writerow(cells)
    return out.getvalue().encode("utf-8-sig")


def build_xlsx(rows: list[dict[str, Any]], names: Mapping[str, str], *, truncated: bool = False) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Karar geçmişi"
    sheet.append(list(HEADERS))
    for row in rows:
        sheet.append(export_cells(row, names))
    note = book.create_sheet("Açıklama")
    note.append([NOT_A_MEASURE])
    note.append(["Boş 'Sonra olanlar' hücresi: henüz kayıtlı bir sonraki olgu yok; karar başarısız demek değildir."])
    note.append(["Tutarlar kendi para biriminde yazılır; farklı para birimleri toplanmaz."])
    if truncated:
        note.append(["Dosya, süzgece uyan en yeni kararlarla sınırlıdır; daha eskiler için süzgeci daraltın."])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
