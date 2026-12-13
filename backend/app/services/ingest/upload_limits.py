"""Pre-parse guard for an uploaded file: refuse a decompression bomb, a huge PDF or a huge table at the door.

`max_upload_size_mb` limits only the COMPRESSED size. A 10 MB .xlsx can hold gigabytes of XML, a 10 MB PDF thousands
of pages. This module judges the file from its structure alone, before any parser runs, and before anything is stored:

* ZIP-based files (.xlsx, .xlsm, .docx, .zip): the central directory is read with `zipfile` and nothing is extracted
  (only 4 bytes of a member, to see whether it is itself an archive). Refused: too many members, total or single-member
  uncompressed size over the limit, a compression ratio over the limit for members above 1 MB, a nested archive.
* PDF: pages are read from the page tree's `/Count` by a bounded byte scan (milliseconds, no parse); only when that is
  inconclusive (object streams, encryption) a parser child counts them. The API process never opens an uploaded PDF.
* XML (e-Fatura / e-Defter): DTD and ENTITY declarations are refused (`app.core.xml_safety`), so no entity expands.
* CSV / .xlsx: refused over the row limit (CSV: line count; .xlsx: each sheet's declared `<dimension>`).

A refusal is `UploadLimitError` (a `FileValidationError`; an EMPTY file is a plain `FileValidationError`, 400, not a limit): a Turkish message that names the reason and the limit.
The parsers keep their own limits (`sheet_*`, `pdf_*`) as the second line; a file this guard cannot judge (a PDF whose
pages cannot be counted, a damaged zip) is left to them rather than refused here.
"""
from __future__ import annotations

import asyncio
import re
import sys
import zipfile
from dataclasses import dataclass
from io import BytesIO

from app.services.upload_service import FileValidationError, validate_xml_payload

_MB = 1024 * 1024
ZIP_EXTENSIONS = frozenset({"xlsx", "xlsm", "docx", "zip"})
_ARCHIVE_NAME = (".zip", ".xlsx", ".xlsm", ".docx", ".jar", ".7z", ".rar", ".gz", ".tgz", ".bz2", ".xz")
_ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_DIMENSION = re.compile(rb'<dimension\s+ref="([A-Za-z]+)?(\d+)?(?::([A-Za-z]+)?(\d+))?"')
_SHEET_XML = re.compile(r"^xl/worksheets/[^/]+\.xml$")
_PDF_COUNT_SECONDS = 30
_PDF_COUNT_MEMORY_MB = 768


class UploadLimitError(FileValidationError):
    """The file is within the size limit but over a structural one (zip bomb, too many pages or rows)."""


@dataclass(frozen=True)
class Limits:
    zip_total: int
    zip_member: int
    zip_ratio: int
    zip_ratio_min: int
    zip_members: int
    pdf_pages: int
    rows: int


def limits_from_settings() -> Limits:
    from app.config import get_settings

    s = get_settings()
    return Limits(
        s.upload_zip_max_uncompressed_mb * _MB, s.upload_zip_max_member_mb * _MB, s.upload_zip_max_ratio,
        s.upload_zip_ratio_min_mb * _MB, s.upload_zip_max_members, s.upload_max_pdf_pages, s.upload_max_rows,
    )


def _mb(n: int) -> str:
    return f"{n / _MB:.0f}"


def check_zip(data: bytes, limits: Limits | None = None) -> None:
    """Judge a ZIP-based file from its central directory; nothing is extracted."""
    lim = limits or limits_from_settings()
    try:
        zf = zipfile.ZipFile(BytesIO(data))
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
        return  # not a readable zip: the parser says so, with its own message
    with zf:
        infos = zf.infolist()
        if len(infos) > lim.zip_members:
            raise UploadLimitError(
                f"Dosya reddedildi: arşivde {len(infos)} parça var; en fazla {lim.zip_members} parçaya izin verilir."
            )
        total = 0
        for info in infos:
            if info.is_dir():
                continue
            size, packed = info.file_size, max(info.compress_size, 1)
            total += size
            if size > lim.zip_member:
                raise UploadLimitError(
                    f"Dosya reddedildi: içindeki bir parça açıldığında {_mb(size)} MB oluyor; "
                    f"tek parça için sınır {_mb(lim.zip_member)} MB."
                )
            if size > lim.zip_ratio_min and size / packed > lim.zip_ratio:
                raise UploadLimitError(
                    f"Dosya reddedildi: içindeki bir parçanın sıkıştırma oranı {size // packed}:1; "
                    f"izin verilen en yüksek oran {lim.zip_ratio}:1 (zip bombası koruması)."
                )
            if total > lim.zip_total:
                raise UploadLimitError(
                    f"Dosya reddedildi: açıldığında en az {_mb(total)} MB oluyor; sınır {_mb(lim.zip_total)} MB "
                    "(zip bombası koruması)."
                )
            if info.filename.lower().endswith(_ARCHIVE_NAME) or _is_nested_archive(zf, info):
                raise UploadLimitError(
                    "Dosya reddedildi: içinde başka bir arşiv (iç içe zip) var; iç içe arşivlere izin verilmez."
                )


def _is_nested_archive(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> bool:
    if info.file_size < 4:
        return False
    try:
        with zf.open(info) as member:
            return member.read(4) in _ZIP_MAGIC
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, ValueError):
        return False  # encrypted or damaged member: the parser reports it


def _col_row(ref: bytes) -> int | None:
    m = _DIMENSION.search(ref)
    if not m:
        return None
    last = m.group(4) or m.group(2)
    return int(last) if last else None


def check_xlsx_rows(data: bytes, max_rows: int) -> None:
    """Each sheet's declared `<dimension>` (read from the first 8 KB of its XML) against the row limit."""
    most = 0
    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            for info in zf.infolist():
                if _SHEET_XML.match(info.filename):
                    with zf.open(info) as member:
                        most = max(most, _col_row(member.read(8192)) or 0)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, ValueError):
        return  # (UploadLimitError is a ValueError: it is raised below, outside this try)
    if most > max_rows:
        raise UploadLimitError(
            f"Dosya reddedildi: bir sayfada {most:,} satır var; en fazla {max_rows:,} satıra izin verilir.".replace(",", ".")
        )


_SHEET_PROBE = 65536


def check_xlsx_not_empty(data: bytes) -> None:
    """Refuse a workbook in which no sheet has a single row (an empty template). A file that is not a readable zip,
    has no worksheet part, or has a sheet larger than the probe is left to the parser: only a certain "empty" is refused."""
    sheets = 0
    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            for info in zf.infolist():
                if not _SHEET_XML.match(info.filename):
                    continue
                sheets += 1
                with zf.open(info) as member:
                    head = member.read(_SHEET_PROBE)
                if b"<row" in head or len(head) >= _SHEET_PROBE:
                    return
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, ValueError):
        return
    if sheets:
        raise FileValidationError("Dosya reddedildi: Excel dosyasında hiç satır yok. Veri içeren bir dosya yükleyin.")


def check_csv_rows(data: bytes, max_rows: int) -> None:
    rows = data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)
    if rows > max_rows:
        raise UploadLimitError(
            f"Dosya reddedildi: {rows:,} satır var; en fazla {max_rows:,} satıra izin verilir.".replace(",", ".")
        )


_PAGES_NODE = re.compile(rb"<<[^<>]*?/Type\s*/Pages\b[^<>]*?>>", re.S)
_COUNT = re.compile(rb"/Count\s+(\d+)")
_CHILD_CODE = (
    "import sys\n"
    "try:\n"
    " import resource;m=int(sys.argv[1])<<20;resource.setrlimit(resource.RLIMIT_AS,(m,m))\n"
    "except Exception:pass\n"
    "n=-1\n"
    "try:\n"
    " import pymupdf\n"
    " d=pymupdf.open(stream=sys.stdin.buffer.read(),filetype='pdf')\n"
    " n=-1 if d.needs_pass else d.page_count\n"
    "except Exception:pass\n"
    "print(n)\n"
)


def pdf_page_count_cheap(data: bytes) -> int | None:
    """Pages from the page-tree nodes' `/Count`, by a regex over the bytes: no parse, a few milliseconds.

    Conclusive only when the page tree is written in the open (no object streams); otherwise None and the isolated
    child counts. A file that understates its `/Count` is still caught by the parser child's `pdf_max_pages`."""
    if b"/ObjStm" in data or b"/Encrypt" in data:
        return None
    counts = [int(m.group(1)) for node in _PAGES_NODE.findall(data) if (m := _COUNT.search(node))]
    return max(counts) if counts else None


def pdf_page_count(data: bytes) -> int | None:
    """Pages of a PDF: the cheap read when it is conclusive, else a parser child (the API never opens the PDF);
    None when it cannot be counted (busy, damaged, encrypted)."""
    cheap = pdf_page_count_cheap(data)
    if cheap is not None:
        return cheap
    from app.services import pdf_isolation

    outcome = pdf_isolation.run_worker(
        [sys.executable, "-I", "-c", _CHILD_CODE, str(_PDF_COUNT_MEMORY_MB)],
        timeout_s=_PDF_COUNT_SECONDS, stdin_data=data, label="a PDF page count",
    )
    if outcome.status != "ok":
        return None
    try:
        pages = int(outcome.out.decode("ascii").strip())
    except ValueError:
        return None
    return pages if pages >= 0 else None


def check_pdf_pages(data: bytes, max_pages: int) -> None:
    pages = pdf_page_count(data)
    if pages == 0:
        raise FileValidationError("Dosya reddedildi: PDF'de hiç sayfa yok. Veri içeren bir dosya yükleyin.")
    if pages is not None and pages > max_pages:
        raise UploadLimitError(f"Dosya reddedildi: PDF'de {pages} sayfa var; en fazla {max_pages} sayfaya izin verilir.")


def check_upload_bytes(ext: str, data: bytes) -> None:
    """THE pre-parse guard. Raises UploadLimitError / FileValidationError; returns when the file may go on."""
    ext = ext.lower().lstrip(".")
    lim = limits_from_settings()
    if not data and ext in ("xlsx", "xlsm", "pdf"):
        raise FileValidationError("Dosya reddedildi: dosya boş (0 bayt). Veri içeren bir dosya yükleyin.")
    if ext in ZIP_EXTENSIONS:
        check_zip(data, lim)
        if ext in ("xlsx", "xlsm"):
            check_xlsx_rows(data, lim.rows)
            check_xlsx_not_empty(data)
    elif ext in ("csv", "txt", "tsv"):
        check_csv_rows(data, lim.rows)
    elif ext == "pdf":
        check_pdf_pages(data, lim.pdf_pages)
    elif ext == "xml":
        validate_xml_payload(data)


async def acheck_upload_bytes(ext: str, data: bytes) -> None:
    """`check_upload_bytes` off the event loop (the PDF page count waits for a child process)."""
    await asyncio.to_thread(check_upload_bytes, ext, data)
