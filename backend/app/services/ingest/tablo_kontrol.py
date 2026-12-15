"""A table nothing can be read from, found by looking at the file itself, before any model is asked.

A statement is read by its date and amount columns. A file with neither (`Ad;Soyad;Şehir`) or with a
header and no rows under it cannot yield a transaction, however it is read: sending it to the
language model only turns "nothing to read" into "the model returned nothing" and a held analysis
with an approve button for zero rows. This module answers one question, deterministically and
without sending a byte anywhere: could this table hold a transaction at all?

It rejects only on the absence of ALL evidence. Any header that names a date or an amount, any
cell that reads as a date, or any column of numbers keeps the file on its way (a date and an amount
under unusual names are still read by the existing column-mapping and direction flow). The code is
stable; the Turkish sentence is the frontend's (`heldAnalysis.unreadable`).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from app.core.turkish import fold
from app.services.csv_validator import FIELD_MAP_CANDIDATES
from app.services.ingest.cells import _parse_date

NO_DATE_AMOUNT_COLUMNS = "no_date_amount_columns"
NO_DATA_ROWS = "no_data_rows"
NO_TRANSACTIONS_READ = "no_transactions_read"
CODES = (NO_DATE_AMOUNT_COLUMNS, NO_DATA_ROWS, NO_TRANSACTIONS_READ)

# The kinds of column a statement is read by, as the person is told them.
EXPECTED_COLUMNS = ("tarih", "tutar (ya da borç / alacak)", "açıklama")

_SCAN_LINES = 400
_HEADERS_SHOWN = 12
_MAX_SAYI = 64      # a number cell is short; a longer one is not a number (and the pattern is never run on it)
_NUMBER = re.compile(r"^[-+(]?\s*\d[\d.,\s]*\)?\s*(?:tl|try|₺|usd|eur|gbp|\$|€)?$", re.IGNORECASE)
_NAMES = {
    kind: {fold(a) for a in FIELD_MAP_CANDIDATES[kind]} | {"transaction_date", "amount_cents", "borc", "alacak"}
    for kind in ("date", "amount")
}


@dataclass(frozen=True)
class Okunamayan:
    """Why no transaction could be read, with what the person needs to fix it."""

    code: str
    headers: list[str]
    rows: int = 0

    def as_dict(self) -> dict[str, object]:
        return {**asdict(self), "expected": list(EXPECTED_COLUMNS)}

    def message(self) -> str:
        """A plain Turkish sentence for logs, the job's error column and API consumers; the UI maps `code`."""
        found = ", ".join(self.headers[:_HEADERS_SHOWN]) or "(başlık yok)"
        if self.code == NO_DATA_ROWS:
            return f"Bu dosyada başlık satırı var ama altında veri satırı yok. Bulunan başlıklar: {found}."
        if self.code == NO_TRANSACTIONS_READ:
            return "Bu dosyadan işlem okunamadı. Dosyanın bir banka ekstresi ya da fatura listesi olduğunu kontrol edin."
        return (
            "Bu dosyada tarih ve tutar sütunları bulunamadı. Başlıkları kontrol edin. "
            f"Bulunan başlıklar: {found}. Beklenen: {', '.join(EXPECTED_COLUMNS)}."
        )


def okunamayan(raw_text: str) -> Okunamayan | None:
    """The check over text that has passed the door's caps (`ingest.readers._read_csv`: size and line length).

    Cells are cut at the header line's delimiter with `str.split`; no CSV parser runs in the parent. Uploaded
    BYTES go through `okunamayan_satirlar(read_sheets(...))` instead, which reads them in the isolated child.
    """
    lines = [ln for ln in raw_text.lstrip("\ufeff").splitlines() if ln.strip()]
    if not lines:
        return None
    delimiter = max((",", ";", "\t"), key=lines[0].count)
    if lines[0].count(delimiter) == 0:
        return None  # not a table: a document the other readers (or the model) may still read
    return okunamayan_satirlar([ln.split(delimiter) for ln in lines[:_SCAN_LINES]], total=len(lines))


def okunamayan_satirlar(rows: list[list[Any]], total: int | None = None) -> Okunamayan | None:
    """The check over rows already read in the isolated child (`sheet_isolation.read_sheets`) or cut from capped text."""
    rows = [[str(c).strip() if c is not None else "" for c in r] for r in rows[:_SCAN_LINES] if any(str(c).strip() for c in r if c is not None)]
    if not rows or max(len(r) for r in rows) < 2:
        return None
    headers = [h for h in rows[0] if h]
    count = total if total is not None else len(rows)
    if count < 2:
        return Okunamayan(NO_DATA_ROWS, headers, 0)
    cells = [c for r in rows for c in r if c]
    if any(fold(c) in _NAMES["date"] | _NAMES["amount"] for c in cells[:60]):  # a title row may precede the header
        return None
    if any(_parse_date(c) for c in cells):
        return None
    for col in range(max(len(r) for r in rows)):
        values = [r[col] for r in rows[1:] if col < len(r) and r[col]]
        if values and sum(1 for v in values if len(v) <= _MAX_SAYI and _NUMBER.match(v)) * 2 >= len(values):
            return None
    return Okunamayan(NO_DATE_AMOUNT_COLUMNS, headers, count - 1)
