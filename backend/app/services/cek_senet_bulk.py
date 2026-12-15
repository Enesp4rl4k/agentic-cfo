"""Çek ve senetlerin toplu girişi: bir tablodan okur, satır satır durumunu söyler, seçilenleri tek işlemde yazar.

A company with forty cheques does not type them one by one. The owner pastes from Excel or uploads an `.xlsx` /
`.csv`; this module READS it (nothing is written), says for every row whether it is ready, incomplete, unreadable or
may already be on the books, and later WRITES the rows the owner ticked through the one function single entry uses
(`cek_senet.create_entry`), all in one transaction: every row or none.

Nothing is guessed. Type, direction and currency are never defaulted (a missing one is "eksik alan", an odd one is
"okunamadı"); a number is read in Turkish writing (`1.250,50`), or as a plain `1250.50`, and a doubtful one is refused,
never rounded; a date is `gg.aa.yyyy` or `yyyy-aa-gg` or an Excel date. Every cell is text: nothing in a cell is ever
evaluated, a leading `=`, `+`, `-` or `@` is kept as the characters it is, and a formula cell holds only the value Excel
saved. The file is opened by the same sandboxed sheet reader as an uploaded statement (`sheet_isolation`).
"""
from __future__ import annotations

import io
import re
import unicodedata
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.open_item import OpenItem
from app.services.cek_senet import INSTRUMENTS, MAX_TEXT, EntryRefused, create_entry
from app.services.sheet_isolation import SheetOkunamadi, read_sheets_full

MAX_ROWS = 500
MAX_PASTE_CHARS = 200_000
MAX_CELL_CHARS = 1000
MAX_CENTS = 10**13
EXAMPLE_MARK = "örnek — silin"
YEAR_RANGE = (2000, 2100)

OK, MISSING, UNREADABLE, DUPLICATE = "ok", "missing", "unreadable", "possible_duplicate"

# field -> (header written in the template, required)
FIELDS: dict[str, tuple[str, bool]] = {
    "instrument": ("Tür", True),
    "direction": ("Yön", True),
    "counterparty": ("Karşı taraf", True),
    "amount": ("Tutar", True),
    "currency": ("Para birimi", True),
    "due": ("Vade", True),
    "bank": ("Banka / keşideci", False),
    "number": ("Numara", False),
}
_LABEL = {"instrument": "tür", "direction": "yön", "counterparty": "karşı taraf", "amount": "tutar",
          "currency": "para birimi", "due": "vade", "bank": "banka / keşideci", "number": "numara"}
_ALIASES: dict[str, tuple[str, ...]] = {
    "instrument": ("tur", "cinsi", "belgeturu"),
    "direction": ("yon", "yonu", "verdigimizaldigimiz"),
    "counterparty": ("karsitaraf", "cari", "carihesap", "unvan", "firma"),
    "amount": ("tutar", "miktar"),
    "currency": ("parabirimi", "doviz", "dovizcinsi", "pb"),
    "due": ("vade", "vadetarihi", "vadesi"),
    "bank": ("banka", "kesideci", "bankakesideci"),
    "number": ("numara", "no", "cekno", "senetno", "belgeno"),
}
_INSTRUMENT = {"cek": "cheque", "cheque": "cheque", "senet": "promissory_note", "bono": "promissory_note",
               "emirsenet": "promissory_note", "promissorynote": "promissory_note"}
_DIRECTION = {"verdigimiz": "payable", "verilen": "payable", "odenecek": "payable", "payable": "payable",
              "aldigimiz": "receivable", "alinan": "receivable", "tahsil": "receivable", "tahsilatedilecek": "receivable",
              "tahsiledilecek": "receivable", "receivable": "receivable"}


class BulkRefused(Exception):
    """The file cannot be read as a whole, or the rows cannot be written; `detail` is the sentence for the owner."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def fold(text: Any) -> str:
    """Letters only, lower case, Turkish letters folded to Latin ones: `Karşı Taraf` -> `karsitaraf`."""
    plain = unicodedata.normalize("NFKD", str(text).replace("İ", "i").replace("I", "i").replace("ı", "i").lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in plain if not unicodedata.combining(c)))


def _cell(value: Any) -> str:
    """A cell as the text it is shown as. A number loses a pointless `.0`; a date is written `yyyy-aa-gg`."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)):
        shown = format(Decimal(repr(value)), "f")
        return shown[:-2] if shown.endswith(".0") else shown
    return str(value).strip()


def _header_of(row: list[Any]) -> dict[str, int] | None:
    found: dict[str, int] = {}
    for index, value in enumerate(row):
        key = fold(value) if isinstance(value, str) else ""
        for field, names in _ALIASES.items():
            if key in names and field not in found:
                found[field] = index
    return found if len(found) >= 2 else None


def table_rows(data: bytes, ext: str) -> list[dict[str, Any]]:
    """The rows of a file's first sheet that has the columns, as written (`row_no` is the row in the file)."""
    try:
        sheets = read_sheets_full(data, ext)
    except SheetOkunamadi as exc:
        raise BulkRefused(exc.tr) from exc
    for _title, rows, hidden in sheets:
        if hidden:
            continue
        for at, row in enumerate(rows[:25]):
            columns = _header_of(row)
            if columns is None:
                continue
            missing = [_LABEL[f] for f, (_h, required) in FIELDS.items() if required and f not in columns]
            if missing:
                raise BulkRefused("Şu sütunlar bulunamadı: " + ", ".join(missing) + ". Şablonu indirip doldurabilirsiniz.")
            return _data_rows(rows[at + 1:], columns, first=at + 2)
    raise BulkRefused("Dosyada sütun başlıkları bulunamadı (tür, yön, karşı taraf, tutar, para birimi, vade). Şablonu indirip doldurabilirsiniz.")


def _data_rows(rows: Iterable[list[Any]], columns: dict[str, int], first: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for offset, row in enumerate(rows):
        fields = {f: _cell(row[i]) if i < len(row) else "" for f, i in columns.items()}
        if not any(fields.values()):
            continue
        if len(out) >= MAX_ROWS:
            raise BulkRefused(f"Bir seferde en çok {MAX_ROWS} satır eklenebilir; dosyayı bölüp parça parça yükleyin. Hiçbir satır okunmadı.")
        out.append({"row_no": first + offset, **{f: fields.get(f, "") for f in FIELDS}, "allow_duplicate": False})
    return out


def table_from_text(text: str) -> list[dict[str, Any]]:
    if len(text) > MAX_PASTE_CHARS:
        raise BulkRefused("Yapıştırılan metin çok uzun; dosya olarak yükleyin ya da parçalara bölün.")
    return table_rows(text.encode("utf-8"), "csv")


# ── one row ────────────────────────────────────────────────────────────────────────────────

def parse_amount(raw: str) -> int:
    """Kuruş from `1.250,50`, `1250,5`, `1.250` (Turkish writing) or `1250.50` (plain). Raises ValueError with the
    reason when it is not clearly one: `1,250` or `1,250.50` could be read two ways, so they are refused."""
    text = re.sub(r"[\s\u00a0]", "", raw)
    if not re.fullmatch(r"[0-9.,]+", text):
        raise ValueError("Tutar yalnızca rakam, nokta ve virgül içermeli; para birimini ayrı sütuna yazın.")
    found = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?", text) or re.fullmatch(r"(\d+)(?:\.(\d{1,2}))?", text)
    if found is None:
        raise ValueError("Tutar sayı olarak okunamadı; 1.250,50 gibi yazın (kuruş en çok iki hane).")
    cents = int(found[1].replace(".", "")) * 100 + int(((found[2] or "") + "00")[:2])
    if cents <= 0:
        raise ValueError("Tutar sıfırdan büyük olmalı.")
    if cents > MAX_CENTS:
        raise ValueError("Tutar çok büyük; yazım hatası olabilir.")
    return cents


def parse_due(raw: str) -> date:
    text = raw.strip()
    match = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", text)
    parts = (int(match[3]), int(match[2]), int(match[1])) if match else None
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?", text)
    if iso:
        parts = (int(iso[1]), int(iso[2]), int(iso[3]))
    if parts is None:
        raise ValueError("Vade gg.aa.yyyy biçiminde olmalı (örnek: 31.12.2030).")
    try:
        day = date(*parts)
    except ValueError:
        raise ValueError("Vade geçerli bir tarih değil.") from None
    if not YEAR_RANGE[0] <= day.year <= YEAR_RANGE[1]:
        raise ValueError("Vade yılı olağan dışı; yazım hatası olabilir.")
    return day


def _short(text: str) -> str:
    return text if len(text) <= 40 else text[:40] + "…"


def _read_fields(fields: dict[str, str]) -> tuple[dict[str, Any], list[str], list[str]]:
    """(parsed entry, missing field labels, reasons a present field could not be read)."""
    missing = [_LABEL[f] for f, (_h, required) in FIELDS.items() if required and not fields.get(f, "").strip()]
    problems: list[str] = []
    entry: dict[str, Any] = {}
    present = {f: v.strip() for f, v in fields.items() if v and v.strip()}
    if any(EXAMPLE_MARK in v.casefold() for v in present.values()):
        return entry, missing, ["Bu şablondaki örnek satır; silin ya da kendi bilginizle değiştirin."]
    for field, value in present.items():
        if len(value) > MAX_CELL_CHARS:
            problems.append(f"{_LABEL[field].capitalize()} çok uzun.")
    if problems:
        return entry, missing, problems
    steps = {
        "instrument": lambda v: _INSTRUMENT[fold(v)],
        "direction": lambda v: _DIRECTION[fold(v)],
        "amount": parse_amount,
        "due": parse_due,
        "currency": _currency,
    }
    reasons = {
        "instrument": "Tür ‘{v}’ okunamadı; çek ya da senet yazın.",
        "direction": "Yön ‘{v}’ okunamadı; verdiğimiz ya da aldığımız yazın.",
    }
    for field, step in steps.items():
        if field not in present:
            continue
        try:
            entry[field] = step(present[field])
        except KeyError:
            problems.append(reasons[field].replace("{v}", _short(present[field])))
        except ValueError as exc:
            problems.append(str(exc))
    for field, limit in (("counterparty", 300), ("bank", MAX_TEXT), ("number", MAX_TEXT)):
        if field in present:
            if len(present[field]) > limit:
                problems.append(f"{_LABEL[field].capitalize()} en çok {limit} karakter olabilir.")
            else:
                entry[field] = present[field]
    return entry, missing, problems


def _currency(value: str) -> str:
    if len(value) == 3 and value.isascii() and value.isalpha():
        return value.upper()
    raise ValueError("Para birimi üç harfli kod olmalı; sistem bir para birimi varsaymaz.")


def duplicate_key(counterparty: str, cents: int, due: date, currency: str) -> tuple[str, int, date, str]:
    return (" ".join(counterparty.casefold().split()), cents, due, currency)


async def existing_keys(db: AsyncSession, org_id: str) -> dict[tuple[str, int, date, str], str]:
    """The company's cheques and notes by (counterparty, amount, due day, currency): what a new row may repeat."""
    rows = (await db.execute(
        select(OpenItem.id, OpenItem.counterparty, OpenItem.amount_cents, OpenItem.due_date, OpenItem.currency)
        .where(OpenItem.org_id == org_id, OpenItem.instrument.in_(INSTRUMENTS), OpenItem.due_date.is_not(None))
    )).all()
    return {duplicate_key(c or "", a, d, (cur or "").upper()): i for i, c, a, d, cur in rows}


def check_rows(raw_rows: list[dict[str, Any]], existing: dict[tuple[str, int, date, str], str]) -> list[dict[str, Any]]:
    """The status of every row. A row is one of: ok, missing (a required field is empty), unreadable (a field is
    there but cannot be read: the reason is said), possible_duplicate (ready, but the same counterparty, amount,
    currency and due day is on the books or earlier in this list). Only `ok` rows start ticked."""
    if len(raw_rows) > MAX_ROWS:
        raise BulkRefused(f"Bir seferde en çok {MAX_ROWS} satır eklenebilir; {len(raw_rows)} satır geldi. Parçalara bölün.")
    seen: dict[tuple[str, int, date, str], int] = {}
    out: list[dict[str, Any]] = []
    for raw in raw_rows:
        fields = {f: str(raw.get(f) or "") for f in FIELDS}
        entry, missing, problems = _read_fields(fields)
        messages = ([f"Eksik alan: {', '.join(missing)}."] if missing else []) + problems
        status, duplicate_of = OK, None
        if missing:
            status = MISSING
        elif problems:
            status = UNREADABLE
        else:
            key = duplicate_key(entry["counterparty"], entry["amount"], entry["due"], entry["currency"])
            if key in existing:
                status, duplicate_of = DUPLICATE, {"kind": "existing", "id": existing[key]}
                messages.append("Mükerrer olabilir: aynı karşı taraf, tutar ve vadeyle kayıtlı bir çek/senet var.")
            elif key in seen:
                status, duplicate_of = DUPLICATE, {"kind": "file", "row_no": seen[key]}
                messages.append(f"Mükerrer olabilir: {seen[key]}. satırla aynı karşı taraf, tutar ve vade.")
            seen.setdefault(key, raw["row_no"])
        out.append({
            "row_no": raw["row_no"], "fields": fields, "status": status, "messages": messages,
            "entry": None if status in (MISSING, UNREADABLE) else {**entry, "due": entry["due"].isoformat()},
            "duplicate_of": duplicate_of, "selected": status == OK, "allow_duplicate": bool(raw.get("allow_duplicate")),
        })
    return out


# ── writing ────────────────────────────────────────────────────────────────────────────────

async def write_rows(
    db: AsyncSession, *, org_id: str, user_id: str, raw_rows: list[dict[str, Any]], today: date,
) -> list[str]:
    """Write every row through `create_entry`, the function single entry uses, in the caller's transaction.

    The rows are checked again here (the preview is not trusted). One row that is not ready, or a possible
    duplicate the owner did not let through, refuses the whole list before anything is written; a refusal while
    writing raises and the caller rolls back, so it is every row or none. The caller commits."""
    if not raw_rows:
        raise BulkRefused("Eklenecek seçili satır yok.")
    checked = check_rows(raw_rows, await existing_keys(db, org_id))
    bad = [r for r in checked if r["status"] in (MISSING, UNREADABLE) or (r["status"] == DUPLICATE and not r["allow_duplicate"])]
    if bad:
        first = bad[0]
        more = f" (ve {len(bad) - 1} satır daha)" if len(bad) > 1 else ""
        raise BulkRefused(f"{first['row_no']}. satır eklenemez: {' '.join(first['messages'])}{more} Hiçbir satır eklenmedi.")
    ids: list[str] = []
    for row in checked:
        e = row["entry"]
        try:
            item = await create_entry(
                db, org_id=org_id, user_id=user_id, instrument=e["instrument"], direction=e["direction"],
                counterparty=e["counterparty"], amount_cents=e["amount"], currency=e["currency"],
                due_date=date.fromisoformat(e["due"]), today=today, bank=e.get("bank"), number=e.get("number"),
            )
        except EntryRefused as exc:
            raise BulkRefused(f"{row['row_no']}. satır eklenemedi: {exc.detail} Hiçbir satır eklenmedi.") from exc
        ids.append(item.id)
    return ids


# ── the template ───────────────────────────────────────────────────────────────────────────

_EXAMPLE = {
    "instrument": "çek", "direction": "verdiğimiz", "counterparty": EXAMPLE_MARK, "amount": "1.250,50",
    "currency": "XXX", "due": "31.12.2030", "bank": "örnek — silin", "number": "0000",
}
_HELP = (
    ("Tür", "çek ya da senet"),
    ("Yön", "verdiğimiz (ödenecek) ya da aldığımız (tahsil edilecek)"),
    ("Karşı taraf", "firma ya da kişi adı"),
    ("Tutar", "1.250,50 ya da 1250,50; yalnızca sayı, para birimi yazmayın"),
    ("Para birimi", "üç harfli kod; her satırda yazılmalı, sistem bir para birimi varsaymaz"),
    ("Vade", "gg.aa.yyyy (örnek: 31.12.2030) ya da Excel tarihi"),
    ("Banka / keşideci", "isteğe bağlı"),
    ("Numara", "isteğe bağlı: çek ya da senet numarası"),
    ("Örnek satır", "‘örnek — silin’ yazan satırı silin ya da değiştirin; silinmezse okunamadı olarak görünür ve eklenmez"),
)


def template_xlsx() -> bytes:
    """An empty workbook: the header row and one clearly fake example row, and a sheet that explains the columns.
    Cells are written as text, so Excel does not turn `1.250,50` or a date into something else."""
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Çek-Senet"
    sheet.append([h for h, _r in FIELDS.values()])
    sheet.append([_EXAMPLE[f] for f in FIELDS])
    for column in sheet.iter_cols(min_row=2, max_row=2):
        column[0].number_format = "@"
    for letter, width in zip("ABCDEFGH", (10, 14, 28, 14, 14, 14, 24, 14), strict=True):
        sheet.column_dimensions[letter].width = width
    help_sheet = book.create_sheet("Açıklama")
    help_sheet.append(["Sütun", "Nasıl yazılır"])
    for name, text in _HELP:
        help_sheet.append([name, text])
    help_sheet.column_dimensions["A"].width = 20
    help_sheet.column_dimensions["B"].width = 100
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def template_csv() -> bytes:
    """The same template as a `;`-separated file (opens in Turkish Excel), with a byte-order mark."""
    lines = [";".join(h for h, _r in FIELDS.values()), ";".join(_EXAMPLE[f] for f in FIELDS)]
    return ("﻿" + "\r\n".join(lines) + "\r\n").encode("utf-8")


__all__ = [
    "DUPLICATE", "MAX_ROWS", "MISSING", "OK", "UNREADABLE", "BulkRefused", "check_rows",
    "table_from_text", "table_rows", "template_csv", "template_xlsx", "write_rows",
]
