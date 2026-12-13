"""An uploaded file is judged by its structure before any parser runs: zip bomb, nested archive, too many members,
too many PDF pages or rows, entity bomb. A refusal is a readable Turkish 4xx and nothing is stored.

Every fixture is built in memory (or under tmp_path); the "bombs" are a few kilobytes of zeros, nothing is expanded.
"""
from __future__ import annotations

import io
import zipfile

import pytest
from sqlalchemy import func, select, text

from app.config import get_settings
from app.models.analysis_job import AnalysisJob
from app.services.ingest import ekle
from app.services.ingest.upload_limits import UploadLimitError, check_upload_bytes
from app.services.upload_service import FileValidationError, stream_to_disk
from tests.api_helpers import kullanici
from tests.db_helpers import gecici_oturum

pymupdf = pytest.importorskip("pymupdf")
MB = 1024 * 1024


def make_zip(members: dict[str, bytes], compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def make_xlsx(rows: int = 3) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for i in range(rows):
        ws.append([f"satir {i}", i])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def make_pdf(pages: int, objstm: bool = False) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page().insert_text((50, 72), "x", fontsize=10)
    data = doc.tobytes(use_objstms=1, garbage=3, deflate=True) if objstm else doc.tobytes()
    doc.close()
    return data


BOMB = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [
 <!ENTITY lol "lol">
 <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
 <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
]>
<Invoice>&lol3;</Invoice>"""
UBL = b'<?xml version="1.0"?><Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"><ID>A1</ID></Invoice>'

# (name, ext, bytes builder, text the message must carry)
REFUSED = {
    "zip_bombasi_oran": ("xlsx", lambda: make_zip({"xl/a.xml": b"\0" * (30 * MB)}), "sıkıştırma oranı"),
    "cok_parca": ("xlsx", lambda: make_zip({f"p{i}.txt": b"a" for i in range(2001)}), "2001 parça"),
    "ic_ice_zip": ("xlsx", lambda: make_zip({"xl/a.xml": b"<a/>", "ek/i.zip": make_zip({"a": b"b"})}), "iç içe"),
    "ic_ice_adsiz": ("xlsx", lambda: make_zip({"ek/veri.dat": make_zip({"a": b"b"}, zipfile.ZIP_STORED)}), "iç içe"),
    "pdf_cok_sayfa": ("pdf", lambda: make_pdf(201), "201 sayfa"),
    "csv_cok_satir": ("csv", lambda: b"a,b\n" * 200_001, "satır"),
    "xml_varlik_bombasi": ("xml", lambda: BOMB, "ENTITY"),
}


@pytest.fixture(autouse=True)
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    return tmp_path


def test_member_over_the_single_member_limit_is_refused(monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_zip_max_member_mb", 1)
    with pytest.raises(UploadLimitError, match=r"tek parça için sınır 1 MB"):
        check_upload_bytes("xlsx", make_zip({"xl/a.bin": b"\0" * (2 * MB)}))


def test_total_uncompressed_over_the_limit_is_refused(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "upload_zip_max_uncompressed_mb", 3)
    monkeypatch.setattr(s, "upload_zip_max_ratio", 100_000)
    with pytest.raises(UploadLimitError, match=r"sınır 3 MB"):
        check_upload_bytes("xlsx", make_zip({f"xl/{i}.xml": b"\0" * MB for i in range(5)}))


@pytest.mark.parametrize("name", list(REFUSED))
def test_each_structural_bomb_is_refused_with_a_readable_reason(name):
    ext, build, text = REFUSED[name]
    with pytest.raises(FileValidationError) as exc:
        check_upload_bytes(ext, build())
    assert "reddedildi" in str(exc.value) or "XML" in str(exc.value)
    assert text in str(exc.value)


def test_a_wide_xlsx_dimension_over_the_row_limit_is_refused():
    sheet = b'<worksheet><dimension ref="A1:C200001"/><sheetData/></worksheet>'
    with pytest.raises(UploadLimitError, match=r"200\.001 satır"):
        check_upload_bytes("xlsx", make_zip({"xl/worksheets/sheet1.xml": sheet}))


@pytest.mark.parametrize("ext,build", [
    ("xlsx", lambda: make_xlsx(50)), ("csv", lambda: b"a,b\n1,2\n" * 10), ("pdf", lambda: make_pdf(3)),
    ("pdf", lambda: make_pdf(200)), ("xml", lambda: UBL), ("docx", lambda: make_zip({"word/document.xml": b"<a/>"})),
])
def test_normal_files_still_pass(ext, build):
    check_upload_bytes(ext, build())


def test_an_unreadable_pdf_is_left_to_the_parser():
    check_upload_bytes("pdf", b"%PDF-1.4 not really a pdf")


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(REFUSED))
async def test_stream_to_disk_stores_nothing_for_a_refused_file(name, storage):
    from fastapi import UploadFile

    ext, build, _ = REFUSED[name]
    with pytest.raises(FileValidationError):
        await stream_to_disk(UploadFile(filename=f"x.{ext}", file=io.BytesIO(build())), ext, 10)
    assert not (storage / "uploads").exists() or not any((storage / "uploads").rglob("*"))


@pytest.mark.asyncio
async def test_the_door_that_batches_refuses_without_a_job_row(storage):
    async with gecici_oturum() as db:
        out = await ekle.dosyalari_ekle(
            db, ekle.Sahip(org_id="org-1", user_id="u1"),
            [("bomba.xlsx", make_zip({"xl/a.xml": b"\0" * (30 * MB)})), ("uzun.pdf", make_pdf(201))],
        )
        assert [d["durum"] for d in out["dosyalar"]] == [ekle.REDDEDILDI] * 2
        assert "sıkıştırma oranı" in out["dosyalar"][0]["mesaj"]
        assert "201 sayfa" in out["dosyalar"][1]["mesaj"]
        assert (await db.execute(select(func.count()).select_from(AnalysisJob))).scalar_one() == 0
    assert not (storage / "uploads").exists() or not any((storage / "uploads").rglob("*"))


@pytest.mark.asyncio
async def test_upload_endpoint_answers_413_in_turkish_and_stores_nothing(client, storage):
    headers, _org, _uid = await kullanici(client, "yukleme@example.com")
    r = await client.post("/api/v1/upload", headers=headers, files={
        "file": ("bomba.xlsx", make_zip({"xl/a.xml": b"\0" * (30 * MB)}), "application/octet-stream")})
    assert r.status_code == 413
    assert "sıkıştırma oranı" in r.text
    r = await client.post("/api/v1/upload", headers=headers, files={
        "file": ("bomba.xml", BOMB, "application/xml")})
    assert r.status_code == 400
    async with client._maker() as db:
        assert (await db.execute(select(func.count()).select_from(AnalysisJob))).scalar_one() == 0
    assert not (storage / "uploads").exists() or not any((storage / "uploads").rglob("*"))


@pytest.mark.parametrize("pages", [5, 150])
def test_the_page_count_is_a_cheap_byte_scan_for_a_plain_pdf(pages, monkeypatch):
    from app.services import pdf_isolation
    from app.services.ingest import upload_limits as ul

    monkeypatch.setattr(pdf_isolation, "run_worker", lambda *a, **k: pytest.fail("child must not start"))
    assert ul.pdf_page_count(make_pdf(pages)) == pages


def test_object_streams_fall_back_to_the_isolated_child_and_still_refuse():
    from app.services.ingest import upload_limits as ul

    pdf = make_pdf(201, objstm=True)
    assert ul.pdf_page_count_cheap(pdf) is None
    with pytest.raises(UploadLimitError, match="201 sayfa"):
        check_upload_bytes("pdf", pdf)


def _empty_xlsx() -> bytes:
    from openpyxl import Workbook

    buf = io.BytesIO()
    Workbook().save(buf)  # one sheet, no row
    return buf.getvalue()


_ZERO_PAGE_PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\n"
    b"trailer<</Root 1 0 R/Size 3>>\n%%EOF\n"
)


@pytest.mark.parametrize("ext,data,reason", [
    ("xlsx", b"", "dosya boş"), ("pdf", b"", "dosya boş"),
    ("xlsx", _empty_xlsx(), "hiç satır yok"), ("pdf", _ZERO_PAGE_PDF, "hiç sayfa yok"),
])
def test_an_empty_xlsx_or_pdf_is_refused_with_a_reason(ext, data, reason):
    with pytest.raises(FileValidationError, match=reason) as exc:
        check_upload_bytes(ext, data)
    assert not isinstance(exc.value, UploadLimitError)  # empty is a 400, not the 413 of a limit


@pytest.mark.asyncio
@pytest.mark.parametrize("ext,data", [("xlsx", _empty_xlsx()), ("pdf", _ZERO_PAGE_PDF), ("xlsx", b"")])
async def test_upload_endpoint_refuses_an_empty_file_and_does_not_count_it(client, storage, ext, data):
    headers, org, _uid = await kullanici(client, "bos@example.com")
    r = await client.post("/api/v1/upload", headers=headers, files={
        "file": (f"bos.{ext}", data, "application/octet-stream")})
    assert r.status_code == 400, r.text
    assert "Dosya reddedildi" in r.text
    async with client._maker() as db:
        assert (await db.execute(select(func.count()).select_from(AnalysisJob))).scalar_one() == 0
        used = (await db.execute(text("SELECT COALESCE(SUM(quantity),0) FROM usage_events WHERE org_id=:o"), {"o": org})).scalar_one()
        assert used == 0
    assert not (storage / "uploads").exists() or not any((storage / "uploads").rglob("*"))
