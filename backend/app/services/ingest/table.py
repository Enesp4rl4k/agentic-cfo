"""Read a spreadsheet the way it was exported, not the way a parser would like it.

Exports are not clean tables. A bank's Excel starts with the account holder,
IBAN and period before the header; a Turkish CSV is separated by ";" and
written in Windows-1254; the last row is "TOPLAM". This module finds the table
inside: the delimiter, the header row, the data rows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from app.core.clock import business_today
from app.core.turkish import fold
from app.parsers.direction import _SUMMARY_LINES, norm_header
from app.services.sheet_child import ayirici as _ayirici  # noqa: F401 (re-exported)
from app.services.sheet_child import (
    metin_coz,  # noqa: F401 (every door reads text through this one)
)

_MAX_BASLIK_ARAMA = 25          # a header is never further down than this

class OkunamayanDosya(ValueError):
    """The file is not a table this module can read; the message is for the person."""


@dataclass
class Tablo:
    basliklar: list[str]
    satirlar: list[list[Any]]
    sayfa: str | None = None
    baslik_satiri: int = 0          # 0-based row of the header in the original
    ust_metin: str = ""             # what the rows above the header say (bank, account): the statement's identity
    ust_satirlar: tuple[str, ...] = ()   # the same, one entry per original row above the header (its cells joined by a space)
    # The reader drops ONLY structurally empty rows and repeated header rows, and counts both. It does not
    # decide what is a transaction: a row that looks like a total is TAGGED here (`toplam_satirlari`, indexes
    # into `satirlar`) and kept. Statements are judged by app.services.ingest.rows (one rule, counted); the
    # converters of non-money sources (staff lists, billing) leave tagged rows out, as they always did.
    bos: int = 0
    baslik_tekrari: int = 0
    toplam_satirlari: frozenset[int] = frozenset()
    # Hidden sheets of the workbook this table came from: not read, and said (the same list on every table).
    gizli_sayfalar: tuple[str, ...] = ()
    # Where each row of `satirlar` was in the sheet or file it came from (1-based), so a row the reader is unsure about is
    # shown to the person as "satır 14", not as "row 9 of the ones that were left". Same length as `satirlar`.
    kaynak_satirlari: tuple[int, ...] = ()


def anahtar(baslik: str) -> str:
    """A header as compared: folded, units and punctuation removed, spaces collapsed.

    "Brüt Maaş (TL)" → "brut maas", "İşlem_Tarihi" → "islem tarihi".
    """
    from app.parsers.direction import MAX_HEADER_CHARS, drop_groups

    if len(str(baslik)) > MAX_HEADER_CHARS:      # not a header: never read (uploaded text is hostile input)
        return ""
    s = drop_groups(fold(str(baslik)))      # (TL), [adet]: one pass, no backtracking
    s = re.sub(r"[₺$€%#*:]", " ", s)
    s = re.sub(r"[_\-./\\]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def satirlari_oku(veri: bytes, uzanti: str) -> list[tuple[str | None, list[list[Any]]]]:
    """Every sheet's rows, as (sheet name, rows). CSV is a single unnamed sheet."""
    uzanti = uzanti.lower().lstrip(".")
    if uzanti in ("xlsx", "xls", "csv", "txt"):
        # The bytes are parsed in the child process (sheet_isolation): zip and XML bombs never reach this one.
        from app.services.sheet_isolation import read_sheets

        return read_sheets(veri, uzanti)
    raise OkunamayanDosya(f".{uzanti} bir tablo dosyası değil.")


def satirlari_oku_gizli(veri: bytes, uzanti: str) -> list[tuple[str | None, list[list[Any]], bool]]:
    """`satirlari_oku` with each sheet's hidden flag (a CSV has no hidden sheet)."""
    uzanti = uzanti.lower().lstrip(".")
    if uzanti not in ("xlsx", "xls"):
        return [(t, r, False) for t, r in satirlari_oku(veri, uzanti)]
    from app.services.sheet_isolation import read_sheets_full

    return read_sheets_full(veri, uzanti)


def bos(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def tabloyu_bul(rows: list[list[Any]], bilinen: set[str], sayfa: str | None = None) -> Tablo | None:
    """The header row is the one naming the most known columns, among the first rows.

    Returns None when no row names at least two known columns — then this is
    not a table any schema describes, and nothing is guessed.
    """
    best_i, best_n = -1, 1
    for i, row in enumerate(rows[:_MAX_BASLIK_ARAMA]):
        n = sum(1 for c in row if not bos(c) and anahtar(str(c)) in bilinen)
        if n > best_n:
            best_i, best_n = i, n
    if best_i < 0:
        return None
    header = ["" if bos(c) else str(c).strip() for c in rows[best_i]]
    while header and not header[-1]:
        header.pop()
    width = len(header)
    data: list[list[Any]] = []
    kaynak: list[int] = []
    empty = repeats = 0
    tagged: set[int] = set()
    heads = [anahtar(h) for h in header]
    for n, row in enumerate(rows[best_i + 1:], start=best_i + 2):
        row = list(row) + [None] * max(0, width - len(row))
        # Cells beyond the header's width are NOT cut away: a row whose only content sits in an unheaded
        # column is a row (it reaches the statement reader, which holds it as misaligned), not a blank one.
        if not any(not bos(c) for c in row[width:]):
            row = row[:width]
        dolu = [c for c in row if not bos(c)]
        if not dolu:
            empty += 1
            continue
        # A page break repeats the header row: not a record.
        if len(dolu) >= 2 and all(not bos(c) and anahtar(str(c)) == heads[i] for i, c in enumerate(row) if not bos(c)):
            repeats += 1
            continue
        if isinstance(dolu[0], str) and is_summary_line(dolu[0]):
            tagged.add(len(data))
        data.append(row)
        kaynak.append(n)
    above = " ".join(str(c) for row in rows[:best_i] for c in row if not bos(c))
    ust_satirlar = tuple(t for row in rows[:best_i] if (t := " ".join(str(c) for c in row if not bos(c))))
    return Tablo(basliklar=header, satirlar=data, sayfa=sayfa, baslik_satiri=best_i, ust_metin=above, ust_satirlar=ust_satirlar,
                 bos=empty, baslik_tekrari=repeats, toplam_satirlari=frozenset(tagged), kaynak_satirlari=tuple(kaynak))


# ── Values ──────────────────────────────────────────────────────────────────

def sayi(v: Any) -> float | None:
    """A number as written in Turkish or English: "45.000,00", "1,234.5", "%12", "(1.500)"."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if bos(v):
        return None
    t = str(v).strip().replace("−", "-").replace("–", "-")    # U+2212 and the en dash are minus signs
    negatif = t.startswith("-") or t.endswith("-") or (t.startswith("(") and t.endswith(")"))
    s = re.sub(r"[^\d,.]", "", t)
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        # "1,500" is fifteen hundred; "12,5" is twelve and a half.
        # A leading zero cannot head a thousands group: "0,500" is a half, not five hundred.
        s = (s.replace(",", "") if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and not parts[0].startswith("0"))
             else s.replace(",", "."))
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[1]) == 3 and len(s.split(".")[0]) <= 3
                              and not s.startswith("0") and not isinstance(v, float)):
        # "45.000" in a Turkish export is forty-five thousand.
        s = s.replace(".", "")
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if negatif else n


_TARIH_BICIMLERI = ("%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d", "%d.%m.%y",
                    "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
                    "%d/%m/%Y %H:%M", "%Y-%m")


# Month names as banks write them in a date cell ("2 Aralık 2026", "02 Ara 2026", "02-Dec-2026"), folded (`fold`): a name is
# the month it says, so such a date needs no day/month evidence. Turkish full and three-letter forms, and the English ones.
_AY_ADLARI: dict[str, int] = {
    **{a: n for n, a in enumerate(("ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik"), 1)},
    **{a: n for n, a in enumerate(("oca", "sub", "mar", "nis", "may", "haz", "tem", "agu", "eyl", "eki", "kas", "ara"), 1)},
    **{a: n for n, a in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                                    "november", "december"), 1)},
    **{a: n for n, a in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)},
}
# One structure, disjoint character classes between the parts: linear on any input (uploaded text is hostile).
_AY_ADLI_TARIH = re.compile(r"^(\d{1,2})[ .\-/]+([a-z]+)\.?[ .,\-/]+(\d{4}|\d{2})(?:[ T]+(\d{1,2}:\d{2})(?::(\d{2}))?)?$")


def yuzyilli_yil(iki_hane: str) -> int | None:
    """A two-digit year as a statement year: 20yy, when that is not later than next year. None otherwise ("99" is not 2099, and no
    century is invented either way: a statement from 1999 is held, not read as 1999)."""
    yil = 2000 + int(iki_hane)
    return yil if yil <= business_today().year + 1 else None


def _ay_adli_tarih(metin: str) -> str | None:
    if len(metin) > 40:
        return None
    m = _AY_ADLI_TARIH.match(fold(metin).strip())
    if m is None or (ay := _AY_ADLARI.get(m.group(2))) is None:
        return None
    yil = int(m.group(3)) if len(m.group(3)) == 4 else yuzyilli_yil(m.group(3))
    if yil is None:
        return None
    saat, dakika = (int(x) for x in m.group(4).split(":")) if m.group(4) else (0, 0)
    try:
        gun = datetime(yil, ay, int(m.group(1)), saat, dakika, int(m.group(5) or 0))
    except ValueError:
        return None
    return gun.isoformat() if (gun.hour or gun.minute or gun.second) else gun.date().isoformat()


def is_summary_line(text: str) -> bool:
    """A summary phrase alone or followed by its amount ("Kapanış Bakiyesi: 1.149,50 TL"): what a table's footer says in ONE
    cell. For spreadsheet cells only; a line of a PDF's text keeps the stricter `is_summary_phrase`."""
    if len(text) > 200:                      # a summary label is short; a long cell is data (and costs nothing to skip)
        return False
    name = norm_header(text)
    if name in _SUMMARY_LINES:
        return True
    words = name.split()                     # trailing numbers off, one pass (no regex on uploaded text)
    while words and words[-1].isdigit():
        words.pop()
    return " ".join(words) in _SUMMARY_LINES


# Excel stores a date as the days since 1899-12-30. A NUMBER cell (not a text one) in a date column between 2000-01-01 and
# 2099-12-31 in that count is read as such; the cell's own number format ("General") is what hid it as a date.
_EXCEL_GUN_BASI = datetime(1899, 12, 30)
_EXCEL_SERI = (36526, 73051)


def tarih(v: Any) -> str | None:
    """ISO date (or date-time when a time was given). Day first, as Turkish dates are written."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and _EXCEL_SERI[0] <= v < _EXCEL_SERI[1]:
        d = _EXCEL_GUN_BASI + timedelta(days=float(v))
        return d.isoformat(timespec="seconds") if (d.hour or d.minute or d.second) else d.date().isoformat()
    if isinstance(v, datetime):
        return v.isoformat() if (v.hour or v.minute or v.second) else v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if bos(v):
        return None
    t = str(v).strip()
    for fmt in _TARIH_BICIMLERI:
        try:
            d = datetime.strptime(t, fmt)
        except ValueError:
            continue
        return d.isoformat() if (d.hour or d.minute) else d.date().isoformat()
    return _ay_adli_tarih(t)
