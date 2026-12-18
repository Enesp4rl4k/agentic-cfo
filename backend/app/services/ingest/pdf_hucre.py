"""A bordered statement table whose cells came out of the PDF one per line, put back into rows.

A PDF table drawn with cell borders (every cell its own text object) is read as

    Tarih / Açıklama / Borç / Alacak / Bakiye / 01.12.2026 / P1-1 / 12.950,00 / 77.700,00 / ...

one line per cell: an EMPTY cell leaves no line, so "which column was the amount in" is gone, and no line pattern of a
text statement matches. Reading every such line as a row (the old way) held each cell as an unreadable line.

Here the lines are only joined back, in the order they came: a row starts at a line that is a date alone and ends when its
money cells are all there (amount and balance when the header has a balance column) or at the next date or page mark. The
joined text has the shape of a plain-text statement ("01.12.2026  P1-1  12.950,00  77.700,00"), whose direction the
balance chain decides (`app.parsers.direction`), exactly as for a statement that was written as plain text. Nothing is
inferred from which column a cell was in: that evidence does not exist in the text. A text that has no header made of
single-word lines is returned as it was.
"""
from __future__ import annotations

import re

from app.parsers.direction import norm_header

_HEADER_WORDS = frozenset({
    "tarih", "islem tarihi", "aciklama", "islem aciklamasi", "borc", "alacak", "tutar", "bakiye", "valor", "sube",
    "date", "description", "debit", "credit", "amount", "balance", "referans", "dekont no", "islem",
})
_DATE_ONLY = re.compile(r"\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d{2})")
_MONEY_CELL = re.compile(r"[-(]?\d{1,3}(?:\.\d{3})*,\d{2}[)-]?(?:\s*(?:TL|TRY|₺))?")
_MIN_HEADER = 4        # a header of fewer one-word lines is no table


def _is_header_cell(line: str) -> bool:
    return len(line) <= 30 and norm_header(line) in _HEADER_WORDS


def _header_runs(lines: list[str]) -> list[tuple[int, int]]:
    runs, start = [], None
    for i, line in enumerate([*lines, ""]):
        if _is_header_cell(line.strip()):
            start = i if start is None else start
        elif start is not None:
            runs.append((start, i))
            start = None
    return [(a, b) for a, b in runs if b - a >= _MIN_HEADER]


def hucreleri_satira_topla(text: str) -> str:
    """`text` with the cell-per-line rows of its statement table joined into lines; unchanged without such a table."""
    lines = text.splitlines()
    runs = _header_runs(lines)
    if not runs:
        return text
    starts = dict(runs)
    out: list[str] = []
    pending: list[str] = []
    money = 0
    cap = 1
    in_table = False

    def flush() -> None:
        nonlocal pending, money
        if pending:
            out.append("  ".join(pending))
        pending, money = [], 0

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if i in starts:
            flush()
            names = [norm_header(x) for x in lines[i:starts[i]]]
            out.append("  ".join(x.strip() for x in lines[i:starts[i]]))
            cap = 2 if "bakiye" in names or "balance" in names else 1
            in_table = True
            i = starts[i]
            continue
        if in_table and _DATE_ONLY.fullmatch(line):
            flush()
            pending = [line]
        elif pending and line and not line.startswith("---"):
            pending.append(line)
            money += 1 if _MONEY_CELL.fullmatch(line) else 0
            if money >= cap:
                flush()
        else:
            flush()
            out.append(lines[i])
        i += 1
    flush()
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")
