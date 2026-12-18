"""The code that reads an uploaded spreadsheet or CSV INSIDE the child process of `sheet_isolation`.

An .xlsx is a zip of XML: a few kilobytes can inflate to gigabytes (zip bomb), and XML can declare entities
that expand the same way (entity bomb). So openpyxl, `zipfile` and the csv module run only here, in a process
that has `RLIMIT_AS` / `RLIMIT_CPU`, a deadline and a capped stdout (`pdf_isolation.run_worker`), and the
parent never touches the bytes. This module is light on purpose (standard library, openpyxl on demand): the
child starts fast and the parent can import `metin_coz` without pulling a parser.

Limits (all from settings, passed as JSON; a breach is a `SheetLimit` the parent shows as a specific refusal):
  file size; zip member count and TOTAL uncompressed size, checked from the zip directory before anything is
  read AND counted again while members are read (a directory can lie); rows, columns and cells returned;
  CSV line length. Over a limit the file is refused, never truncated: no row is dropped silently.
openpyxl runs `read_only=True, data_only=True`, and with `defusedxml` (a missing or disabled defusedxml is
a refusal, not a quiet fallback to the stdlib parser).

Protocol: argv = [ext, mem_mb, cpu_s, limits_json]; the file's bytes arrive on stdin; stdout is one JSON object,
`{"sheets": [{"title": ..., "rows": [[cell, ...], ...]}]}` or `{"refusal": {"code": ..., "params": {...}}}`.
A cell is null, a string, a number, a bool, or a one-letter tagged list for a date/time (`["d", iso]`).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import zipfile
from datetime import date, datetime, time, timedelta
from html.parser import HTMLParser
from typing import Any

_MAX_BASLIK_ARAMA = 25   # a header is never further down than this (table.py shares the number)


class SheetLimit(BaseException):
    """A limit was hit. BaseException on purpose: a library's `except Exception` must not swallow it."""

    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


# ── Text: shared by the child and by every door that reads a CSV or text file as text ────────

def kodlama_tani(veri: bytes) -> tuple[str, str]:
    """(text, encoding name) of a file as written. THE decision rule, in this order, first that decodes wins:

      1. a UTF-16 byte-order mark, or the NUL bytes every ASCII character carries in BOM-less UTF-16 -> "utf-16";
      2. UTF-8, with or without a BOM (a file that is valid UTF-8 is UTF-8: Turkish text in cp1254 is almost never
         valid UTF-8 by accident, because "Ã", "Ä" and "Å" followed by a continuation byte do not occur in it) -> "utf-8-sig";
      3. Windows-1254 (what Turkish Windows tools write; a superset of ISO-8859-9's letters) -> "cp1254";
      4. ISO-8859-9, which decodes every byte -> "iso-8859-9" (the rare file with a byte cp1254 leaves undefined).
    The name is reported to the person in the upload preview, so the decision is never silent.
    """
    # UTF-16 (Excel's "Unicode Text" export, some bank tools) is recognised by its byte-order mark, or by the NUL
    # bytes every ASCII character carries in it. Decoded as cp1254 it is NUL-riddled garbage no reader can use.
    if veri[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return veri.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            pass
    elif len(veri) >= 8 and veri[:200].count(b"\x00") * 3 >= len(veri[:200]):
        for enc in ("utf-16-le", "utf-16-be"):
            try:
                text = veri.decode(enc)
            except UnicodeDecodeError:
                continue
            head = text[:200]
            if "\x00" not in text and sum(c.isprintable() or c in "\r\n\t" for c in head) >= len(head) * 0.95:
                return text, "utf-16"
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return veri.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return veri.decode("iso-8859-9"), "iso-8859-9"


def metin_coz(veri: bytes) -> str:
    """Text of a file as written (`kodlama_tani` says how it is decided).

    Turkish bank and ERP exports are very often Windows-1254; every door that reads a CSV or text file as
    text goes through this one, so they cannot disagree. The detection is bounded: fixed candidates,
    each one pass over a file the upload cap has already bounded.
    """
    return kodlama_tani(veri)[0]


def _kayitlar(metin: str, en_cok: int) -> list[str]:
    """The first `en_cok` non-empty CSV RECORDS, quotes and all: a line break inside a quoted cell (a description
    that runs over three lines) does not end a record. One linear pass; text whose quotes never close is split by
    physical line instead (a stray quote in a description must not swallow the file)."""
    kayitlar: list[str] = []
    bas = 0
    tirnakta = False
    for i, c in enumerate(metin):
        if c == '"':
            tirnakta = not tirnakta
        elif c in "\r\n" and not tirnakta:
            if metin[bas:i].strip():
                kayitlar.append(metin[bas:i])
                if len(kayitlar) >= en_cok:
                    return kayitlar
            bas = i + 1
    if tirnakta:
        return [s for s in metin.splitlines() if s.strip()][:en_cok]
    if metin[bas:].strip() and len(kayitlar) < en_cok:
        kayitlar.append(metin[bas:])
    return kayitlar


def _tirnak_disi_say(kayit: str, d: str) -> int:
    n, tirnakta = 0, False
    for c in kayit:
        if c == '"':
            tirnakta = not tirnakta
        elif c == d and not tirnakta:
            n += 1
    return n


def ayirici(metin: str) -> str:
    satirlar = _kayitlar(metin, _MAX_BASLIK_ARAMA)
    best, best_score = ",", -1
    for d in (";", "\t", ",", "|"):
        counts = [c for c in (_tirnak_disi_say(s, d) for s in satirlar) if c]     # records WITHOUT the character (a preamble) do not vote
        if not counts:
            continue
        # The delimiter is the one most lines agree on, weighted by how many
        # columns that makes: "1.234,56" puts commas in amounts, not in headers.
        mode = max(set(counts), key=counts.count)
        score = counts.count(mode) * mode
        if score > best_score:
            best, best_score = d, score
    return best


def check_text_bytes(veri: bytes, max_bytes: int, max_line_chars: int) -> None:
    """Raise `SheetLimit` for a CSV or text file over the size cap, or with a line longer than the cap."""
    if len(veri) > max_bytes:
        raise SheetLimit("sheet_too_large", size_mb=f"{len(veri) / 1024 / 1024:.1f}", limit_mb=max(1, max_bytes // (1024 * 1024)))
    # Linear scan, no copy: any run of `max_line_chars + 1` bytes without a line break.
    if re.search(rb"[^\r\n]{%d}" % (max_line_chars + 1), veri):
        raise SheetLimit("csv_line_too_long", limit=max_line_chars)


# ── Cells as JSON ────────────────────────────────────────────────────────────────────────────

def encode_cell(v: Any) -> Any:
    if v is None or isinstance(v, (str, bool, int, float)):
        return v
    if isinstance(v, datetime):   # before date: datetime is a date
        return ["dt", v.isoformat()]
    if isinstance(v, date):
        return ["d", v.isoformat()]
    if isinstance(v, time):
        return ["t", v.isoformat()]
    if isinstance(v, timedelta):
        return ["td", v.total_seconds()]
    return str(v)


def decode_cell(v: Any) -> Any:
    if isinstance(v, list) and len(v) == 2:
        tag, val = v
        if tag == "dt":
            return datetime.fromisoformat(val)
        if tag == "d":
            return date.fromisoformat(val)
        if tag == "t":
            return time.fromisoformat(val)
        if tag == "td":
            return timedelta(seconds=val)
    return v


# ── xlsx ─────────────────────────────────────────────────────────────────────────────────────

class _Count:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.total = 0

    def add(self, n: int) -> None:
        self.total += n
        if self.total > self.limit:
            raise SheetLimit("sheet_uncompressed_too_large", limit_mb=max(1, self.limit // (1024 * 1024)))


class _CountingFile:
    """A zip member as openpyxl reads it, counting every byte that comes out against the file's total."""

    def __init__(self, inner: Any, count: _Count) -> None:
        self._inner, self._count = inner, count

    def read(self, n: int = -1) -> bytes:
        data = self._inner.read(n)
        self._count.add(len(data))
        return data

    def read1(self, n: int = -1) -> bytes:
        data = self._inner.read1(n)
        self._count.add(len(data))
        return data

    def readline(self, limit: int = -1) -> bytes:
        data = self._inner.readline(limit)
        self._count.add(len(data))
        return data

    def __iter__(self) -> _CountingFile:
        return self

    def __next__(self) -> bytes:
        line = self.readline()
        if not line:
            raise StopIteration
        return line

    def __enter__(self) -> _CountingFile:
        return self

    def __exit__(self, *exc: Any) -> None:
        self._inner.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def check_zip_directory(data: bytes, limits: dict[str, int]) -> None:
    """From the zip directory alone, before any member is read."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError) as exc:
        raise SheetLimit("sheet_unreadable") from exc
    if len(infos) > limits["max_zip_members"]:
        raise SheetLimit("sheet_too_many_members", members=len(infos), limit=limits["max_zip_members"])
    declared = sum(i.file_size for i in infos)
    if declared > limits["max_uncompressed"]:
        raise SheetLimit("sheet_uncompressed_too_large", limit_mb=max(1, limits["max_uncompressed"] // (1024 * 1024)))


@contextlib.contextmanager
def counting_zip_reads(limit: int):
    """While active, every member opened from any ZipFile in this (child) process counts against `limit`."""
    count = _Count(limit)
    original = zipfile.ZipFile.open

    def guarded(self: zipfile.ZipFile, name: Any, mode: str = "r", pwd: Any = None, *, force_zip64: bool = False):
        member = original(self, name, mode, pwd, force_zip64=force_zip64)
        return _CountingFile(member, count) if mode == "r" else member

    zipfile.ZipFile.open = guarded  # type: ignore[method-assign]
    try:
        yield count
    finally:
        zipfile.ZipFile.open = original  # type: ignore[method-assign]


def _trim(row: tuple[Any, ...]) -> list[Any]:
    cells = list(row)
    while cells and cells[-1] is None:
        cells.pop()
    return cells


def _caused_by_defused(exc: BaseException | None) -> bool:
    """openpyxl wraps XML errors in a ValueError; the refusal of an entity or DTD is somewhere down the chain."""
    from defusedxml import DefusedXmlException

    seen = 0
    while exc is not None and seen < 10:
        if isinstance(exc, DefusedXmlException):
            return True
        exc, seen = exc.__cause__ or exc.__context__, seen + 1
    return False


def read_xlsx(data: bytes, limits: dict[str, int], *, check_directory: bool = True) -> list[dict[str, Any]]:
    from openpyxl.xml import DEFUSEDXML

    if not DEFUSEDXML:   # openpyxl would fall back to the stdlib parser, which expands entities
        raise SheetLimit("sheet_unreadable", reason="defusedxml is not active")
    if check_directory:
        check_zip_directory(data, limits)
    from openpyxl import load_workbook

    sheets: list[dict[str, Any]] = []
    cells = 0
    with counting_zip_reads(limits["max_uncompressed"]) as count:
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            if _caused_by_defused(exc):
                raise SheetLimit("sheet_unsafe_xml") from exc
            if count.total > count.limit:
                raise SheetLimit("sheet_uncompressed_too_large", limit_mb=max(1, count.limit // (1024 * 1024))) from exc
            raise SheetLimit("sheet_unreadable") from exc
        try:
            for ws in wb.worksheets:
                rows: list[list[Any]] = []
                width = 0
                for raw in ws.iter_rows(values_only=True):
                    row = _trim(raw)
                    if len(row) > limits["max_columns"]:
                        raise SheetLimit("sheet_too_many_columns", sheet=ws.title, limit=limits["max_columns"])
                    if len(rows) >= limits["max_rows"]:
                        raise SheetLimit("sheet_too_many_rows", sheet=ws.title, limit=limits["max_rows"])
                    cells += len(row)
                    if cells > limits["max_cells"]:
                        raise SheetLimit("sheet_too_many_cells", limit=limits["max_cells"])
                    width = max(width, len(row))
                    rows.append(row)
                # The rows had been padded to the sheet's width by openpyxl; keep them that way (see `sheet_isolation`).
                sheets.append({"title": ws.title, "rows": [[encode_cell(c) for c in r] for r in rows], "width": width,
                       "hidden": ws.sheet_state != "visible"})
        except Exception as exc:
            if _caused_by_defused(exc):
                raise SheetLimit("sheet_unsafe_xml") from exc
            raise
        finally:
            wb.close()
    return sheets


# ── csv ──────────────────────────────────────────────────────────────────────────────────────

def read_csv(data: bytes, limits: dict[str, int]) -> list[dict[str, Any]]:
    import csv

    check_text_bytes(data, limits["max_bytes"], limits["max_csv_line_chars"])
    metin = metin_coz(data)
    csv.field_size_limit(limits["max_csv_line_chars"])
    rows: list[list[str]] = []
    cells = 0
    try:
        for r in csv.reader(io.StringIO(metin, newline=""), delimiter=ayirici(metin)):
            if len(r) > limits["max_columns"]:
                raise SheetLimit("sheet_too_many_columns", sheet="", limit=limits["max_columns"])
            if len(rows) >= limits["max_rows"]:
                raise SheetLimit("sheet_too_many_rows", sheet="", limit=limits["max_rows"])
            cells += len(r)
            if cells > limits["max_cells"]:
                raise SheetLimit("sheet_too_many_cells", limit=limits["max_cells"])
            rows.append(list(r))
    except csv.Error as exc:
        raise SheetLimit("csv_line_too_long", limit=limits["max_csv_line_chars"]) from exc
    return [{"title": None, "rows": rows, "width": 0}]


# ── xls: the old binary format (OLE2 / BIFF), and the "xls" a bank writes as an HTML table or as text ──────────────

_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_HTML_STARTS = (b"<html", b"<!doctype html", b"<table", b"<head", b"<body", b"<meta")


def _tablo_html_mi(data: bytes) -> bool:
    return data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower().startswith(_HTML_STARTS)


def _hucre_sayilari(limits: dict[str, int]) -> Any:
    """A counter of rows and cells shared by the readers of one file: over a limit the file is refused, never cut."""
    state = {"cells": 0}

    def add(sheet: str, row: list[Any], rows_so_far: int) -> None:
        if len(row) > limits["max_columns"]:
            raise SheetLimit("sheet_too_many_columns", sheet=sheet, limit=limits["max_columns"])
        if rows_so_far >= limits["max_rows"]:
            raise SheetLimit("sheet_too_many_rows", sheet=sheet, limit=limits["max_rows"])
        state["cells"] += len(row)
        if state["cells"] > limits["max_cells"]:
            raise SheetLimit("sheet_too_many_cells", limit=limits["max_cells"])

    return add


def _xls_hucresi(book: Any, cell: Any) -> Any:
    import xlrd

    kind, value = cell.ctype, cell.value
    if kind in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return None
    if kind == xlrd.XL_CELL_NUMBER:
        return int(value) if float(value).is_integer() and abs(value) < 1e15 else value
    if kind == xlrd.XL_CELL_DATE:
        try:
            return xlrd.xldate_as_datetime(value, book.datemode)
        except (xlrd.XLDateError, OverflowError, ValueError):
            return str(value)          # a date that is no date: the pipeline holds the row with the cell as written
    if kind == xlrd.XL_CELL_BOOLEAN:
        return bool(value)
    if kind == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code.get(value, "#ERR")      # shown as text, so the row waits instead of reading 0
    return value


def read_xls(data: bytes, limits: dict[str, int]) -> list[dict[str, Any]]:
    """The old Excel format. xlrd reads cell values only: it has no macro engine and evaluates no formula."""
    import xlrd

    try:
        book = xlrd.open_workbook(file_contents=data, formatting_info=False, on_demand=False)
    except Exception as exc:   # xlrd raises XLRDError, but also struct/index errors on damaged or hostile bytes
        raise SheetLimit("sheet_unreadable") from exc
    sayac = _hucre_sayilari(limits)
    sheets: list[dict[str, Any]] = []
    try:
        for sh in book.sheets():
            if sh.nrows > limits["max_rows"]:
                raise SheetLimit("sheet_too_many_rows", sheet=sh.name, limit=limits["max_rows"])
            rows: list[list[Any]] = []
            width = 0
            for r in range(sh.nrows):
                row = _trim(tuple(_xls_hucresi(book, c) for c in sh.row(r)))
                sayac(sh.name, row, len(rows))
                width = max(width, len(row))
                rows.append(row)
            sheets.append({"title": sh.name, "rows": [[encode_cell(c) for c in r] for r in rows], "width": width,
                           "hidden": sh.visibility != 0})
    finally:
        book.release_resources()
    return sheets


class _HtmlTablolari(HTMLParser):
    """The <table>s of an HTML page as rows of text. Only the outermost tables are rows and cells; text of a nested
    table joins the cell it sits in. Scripts and styles are not text. Nothing is fetched or executed."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[Any]]] = []
        self._depth = 0
        self._row: list[Any] | None = None
        self._cell: list[str] | None = None
        self._span = 1
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "table":
            self._depth += 1
            if self._depth == 1:
                self.tables.append([])
        elif self._depth == 1 and tag == "tr":
            self._row = []
        elif self._depth == 1 and tag in ("td", "th") and self._row is not None:
            self._cell = []
            try:
                self._span = max(1, min(int(dict(attrs).get("colspan") or 1), 50))
            except ValueError:
                self._span = 1
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif self._depth == 1 and tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = " ".join("".join(self._cell).split())
            self._row.extend([text or None] + [None] * (self._span - 1))
            self._cell = None
        elif self._depth == 1 and tag == "tr" and self._row is not None:
            self.tables[-1].append(_trim(tuple(self._row)))
            self._row = None
        elif tag == "table" and self._depth:
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._cell is not None and not self._skip:
            self._cell.append(data)


def read_html_tablo(data: bytes, limits: dict[str, int]) -> list[dict[str, Any]]:
    parser = _HtmlTablolari()
    parser.feed(metin_coz(data))
    parser.close()
    sayac = _hucre_sayilari(limits)
    sheets: list[dict[str, Any]] = []
    for n, rows in enumerate(t for t in parser.tables if t):
        title = f"Tablo {n + 1}"
        width = 0
        for i, row in enumerate(rows):
            sayac(title, row, i)
            width = max(width, len(row))
        sheets.append({"title": title, "rows": [[encode_cell(c) for c in r] for r in rows], "width": width, "hidden": False})
    if not sheets:
        raise SheetLimit("sheet_unreadable")
    return sheets


def read_eski_excel(data: bytes, limits: dict[str, int]) -> list[dict[str, Any]]:
    """A file named .xls is one of three things; the bytes say which, the name does not:
    the OLE2 binary (xlrd), an HTML table (what some internet banks export), or plain text (CSV / tab separated)."""
    if data.startswith(_OLE2):
        return read_xls(data, limits)
    if _tablo_html_mi(data):
        return read_html_tablo(data, limits)
    if b"\x00" in data[:4096] and data[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise SheetLimit("sheet_unreadable")      # neither OLE2, HTML nor text: not a spreadsheet this reader knows
    return read_csv(data, limits)


# ── Entry point ──────────────────────────────────────────────────────────────────────────────

def parse(data: bytes, ext: str, limits: dict[str, int]) -> dict[str, Any]:
    try:
        if len(data) > limits["max_bytes"]:
            raise SheetLimit("sheet_too_large", size_mb=f"{len(data) / 1024 / 1024:.1f}", limit_mb=max(1, limits["max_bytes"] // (1024 * 1024)))
        if ext == "xlsx":
            return {"sheets": read_xlsx(data, limits)}
        return {"sheets": read_eski_excel(data, limits) if ext == "xls" else read_csv(data, limits)}
    except SheetLimit as limit:
        return {"refusal": {"code": limit.code, "params": limit.params}}
    except MemoryError:   # a resource limit, said as such: not "damaged"
        return {"refusal": {"code": "sheet_memory", "params": {}}}


def _child_main(argv: list[str]) -> int:
    # Before openpyxl is imported: with lxml present openpyxl parses most parts with lxml, which tolerates an
    # entity declaration; with this off, EVERY part goes through defusedxml, which refuses it.
    os.environ.update(OPENPYXL_LXML="False")
    ext, mem_mb, cpu_s = argv[1], int(argv[2]), int(argv[3])
    limits = {k: int(v) for k, v in json.loads(argv[4]).items()}
    from app.services.pdf_isolation import _apply_limits

    _apply_limits(mem_mb, cpu_s)
    data = sys.stdin.buffer.read(limits["max_bytes"] + 1)
    with contextlib.redirect_stdout(sys.stderr):
        result = parse(data, ext, limits)
    sys.stdout.write(json.dumps(result))
    return 0


if __name__ == "__main__":
    from app.services import sheet_child

    raise SystemExit(sheet_child._child_main(sys.argv))
