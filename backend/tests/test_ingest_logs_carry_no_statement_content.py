"""A statement's content never reaches a log record.

Policy (app/core/log_safe.py): logs carry ids, counts, column names, the error class and where it happened, and a file
name's hash and extension. Not a row value, a counterparty name, an IBAN, an amount, a file's text, or an exception
message (parsers and the database build those out of the failing row).

Each case below writes the sentinels into a file, takes it through the real door (`ekle.dosyalari_ekle`), the worker
(`run_cfo_analysis`: parse, held rows, ledger), and the readers the owner opens next (held rows, Monday briefing,
cash radar), with every record of every logger captured at DEBUG. The sentinels are built at run time: no real-looking
IBAN or name sits in the tree.
"""
from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
import pytest_asyncio

from app.config import get_settings
from app.models.organization import Organization
from app.services.ingest import ekle
from tests.api_helpers import arka_plan_bitsin, kullanici
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (the shared client fixture)

pytestmark = pytest.mark.real_currency

NAME = "Zorvexal " + "Kuark" + " Ltd"                     # a counterparty that exists nowhere
IBAN = "TR" + "".join(str((i * 7 + 3) % 10) for i in range(24))
AMOUNT = "7" + ".654" + ".321" + ",98"                    # 7.654.321,98
SENTINELS = {
    "name": NAME.lower(), "word": "zorvexal", "iban": IBAN.lower(), "iban_head": IBAN[:14].lower(),
    "amount": "7.654.321", "amount_digits": "765432198", "amount_plain": "7654321",
}
ROW = f"{NAME} {IBAN}"
HEAD = "Tarih;Açıklama;Borç;Alacak;Bakiye\n"
GOOD = "05.01.2026;Kira;5.000,00;;100.000,00\n06.01.2026;Satış;;10.000,00;110.000,00\n07.01.2026;Gaz;1.000,00;;109.000,00\n"
_STD = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}


def csv_bytes(*rows: str) -> bytes:
    return (HEAD + GOOD + "".join(rows)).encode("utf-8")


def xlsx_bytes(sheets: dict[str, list[list[Any]]]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# name -> (file name, bytes, org states its currency)
CASES = {
    "happy_bank_statement": ("ekstre.csv", csv_bytes(f"08.01.2026;{ROW};{AMOUNT};;101.000,00\n"), True),
    "bad_row_amount": ("ekstre.csv", csv_bytes(f"08.01.2026;{ROW};{ROW};;101.000,00\n"), True),
    "bad_date": ("ekstre.csv", csv_bytes(f"{NAME};{ROW};{AMOUNT};;101.000,00\n"), True),
    "unknown_currency": ("ekstre.csv", (
        "Tarih;Açıklama;Tutar;Para Birimi;Bakiye\n"
        f"05.01.2026;{ROW};{AMOUNT};XQ{NAME};100.000,00\n06.01.2026;Satış;10.000,00;TRY;110.000,00\n"
        "07.01.2026;Gaz;-1.000,00;TRY;109.000,00\n").encode(), True),
    "held_no_currency_stated": ("ekstre.csv", csv_bytes(f"08.01.2026;{ROW};{AMOUNT};;101.000,00\n"), False),
    "open_invoices_without_direction": ("acik.csv", (
        "Tedarikçi Unvanı;Belge Numarası;Tarih;Vade;Borç Bakiye;Alacak Bakiye;Döviz\n"
        f"{NAME};TB100;03.10.2026;02.11.2026;{AMOUNT};;TL\nKaya Tekstil AŞ;TB101;09.10.2026;08.11.2026;;15.137,41;TL\n"
        "İpek Ambalaj AŞ;TB102;15.10.2026;14.11.2026;18.274,82;;TL\nIşık Lojistik;TB103;21.10.2026;20.11.2026;;21.412,23;TL\n"
        "Çelik Makina Ltd;TB104;27.10.2026;26.11.2026;24.549,64;;TL\n").encode(), True),
    "wrong_sheet": ("kitap.xlsx", xlsx_bytes({
        "Notlar": [["Not", "Kişi"], [ROW, AMOUNT], [NAME, IBAN]], "Kapak": [[ROW], [AMOUNT]]}), True),
}


def _rendered(record: logging.LogRecord) -> str:
    parts = [record.getMessage(), record.name]
    if record.exc_info:
        parts.append("".join(logging.Formatter().formatException(record.exc_info)))
    parts.append(str(record.exc_text or ""))
    parts.append(str(record.stack_info or ""))
    parts.extend(f"{k}={v!r}" for k, v in record.__dict__.items() if k not in _STD)
    return "\n".join(parts)


def leaks(caplog) -> list[str]:
    found = set()
    for record in caplog.records:
        text = _rendered(record).lower()
        found |= {f"{label} in [{record.name}] {record.getMessage()[:60]!r}" for label, s in SENTINELS.items() if s in text}
    return sorted(found)


@pytest_asyncio.fixture
async def env(ortam, monkeypatch):  # noqa: F811
    async def no_model(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", no_model)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(ortam[1] / "depo"), raising=False)
    yield ortam


async def ingest_and_read(client, monkeypatch, name: str, data: bytes, states_currency: bool) -> list[str]:
    """The file through the door and the worker, then everything the owner opens next. Returns the job ids run."""
    from app.worker import run_cfo_analysis

    headers, org_id, user_id = await kullanici(client, f"{uuid4().hex[:10]}@x.com")
    async with client._maker() as db:
        if states_currency:
            org = await db.get(Organization, org_id)
            org.base_currency, org.base_currency_confirmed_at = "TRY", datetime.now(UTC)
        out = await ekle.dosyalari_ekle(db, ekle.Sahip(org_id, user_id), [(name, data)])
        await db.commit()
    jobs = [d["job_id"] for d in out["dosyalar"] if d.get("job_id")]
    for job_id in jobs:
        await run_cfo_analysis({}, job_id)
    await arka_plan_bitsin()
    questions = (await client.get("/api/v1/held-rows/file-questions", headers=headers)).json()["data"]["files"]
    for q in questions:
        choice = [o for o in q["options"] if o in ("as_read", "inverted", "only_income", "only_expense")]
        if choice:
            await client.post("/api/v1/held-rows/file-direction", headers=headers,
                              json={"job_id": q["job_id"], "file_key": q["file_key"], "answer": choice[0]})
    for path in ("/api/v1/held-rows", "/api/v1/briefing/monday", "/api/v1/ledger/cash-radar"):
        await client.get(path, headers=headers)
    return jobs


@pytest.mark.parametrize("case", list(CASES))
async def test_no_log_record_carries_the_statement(env, monkeypatch, caplog, case):
    client, _ = env
    name, data, states_currency = CASES[case]
    caplog.set_level(logging.DEBUG)
    jobs = await ingest_and_read(client, monkeypatch, name, data, states_currency)
    assert caplog.records, "nothing was logged: the capture is not working"
    assert leaks(caplog) == []
    if case != "wrong_sheet":
        assert jobs, f"{case}: the file never became a job, so the ingest path was not exercised"


async def test_a_file_over_the_size_limit_is_refused_without_its_content_in_a_log(env, monkeypatch, caplog):
    client, _ = env
    headers, _org, _uid = await kullanici(client, "buyuk@x.com")
    monkeypatch.setattr(get_settings(), "max_upload_size_mb", 1)
    body = (HEAD + f"08.01.2026;{ROW};{AMOUNT};;101.000,00\n" * 30_000).encode("utf-8")
    caplog.set_level(logging.DEBUG)
    r = await client.post("/api/v1/upload", headers=headers, files={"file": ("buyuk.csv", body, "text/csv")})
    assert r.status_code in (400, 413), r.text
    assert leaks(caplog) == []


async def test_a_file_over_the_row_limit_is_refused_without_its_content_in_a_log(env, monkeypatch, caplog):
    client, _ = env
    headers, _org, _uid = await kullanici(client, "cok@x.com")
    monkeypatch.setattr(get_settings(), "upload_max_rows", 5)
    body = (HEAD + f"08.01.2026;{ROW};{AMOUNT};;101.000,00\n" * 50).encode("utf-8")
    caplog.set_level(logging.DEBUG)
    r = await client.post("/api/v1/upload", headers=headers, files={"file": ("cok.csv", body, "text/csv")})
    assert r.status_code in (400, 413), r.text
    assert leaks(caplog) == []


# ── the pieces that make the policy true ──────────────────────────────────────

def test_the_scan_sees_a_leak_when_there_is_one(caplog):
    """A string built BEFORE logging sees it is what the scan must still catch: the central guard (app/core/log_guard.py)
    removes exception messages, not text a call site has already rendered."""
    caplog.set_level(logging.DEBUG)
    logging.getLogger("probe").warning("row failed: %s", ROW)
    logging.getLogger("probe").warning(f"cannot read {AMOUNT}")
    assert len(leaks(caplog)) >= 3


def test_an_exception_message_never_reaches_the_scan(caplog):
    caplog.set_level(logging.DEBUG)
    try:
        raise ValueError(f"cannot read {ROW} {AMOUNT}")
    except ValueError as exc:
        logging.getLogger("probe").exception("failed")
        logging.getLogger("probe").warning("failed: %s", exc)
    assert caplog.records
    assert leaks(caplog) == []


def test_exc_summary_names_the_class_and_the_place_and_never_the_message():
    from app.core.log_safe import exc_summary

    try:
        raise ValueError(f"cannot read {ROW}")
    except ValueError as exc:
        said = exc_summary(exc)
    assert said.startswith("ValueError at test_ingest_logs_carry_no_statement_content.py:")
    assert NAME not in said


def test_validation_summary_drops_the_rejected_input():
    from app.core.log_safe import validation_summary

    errors = [{"loc": ("body", "rows", 3, "amount"), "type": "float_parsing", "msg": "bad", "input": ROW}]
    said = validation_summary(errors)
    assert said == "1 error(s): body.rows.3.amount:float_parsing"


def test_file_tag_keeps_the_extension_and_hides_the_name():
    from app.core.log_safe import file_tag

    tag = file_tag(f"/uploads/{NAME} ekstre.XLSX")
    assert tag.endswith(".xlsx")
    assert "zorvexal" not in tag.lower()


async def test_a_validation_error_log_line_says_where_not_what(client_for_validation, caplog):
    caplog.set_level(logging.DEBUG)
    r = await client_for_validation.post("/api/v1/auth/login", json={"email": ROW, "password": 12345})
    assert r.status_code == 422
    assert leaks(caplog) == []
    assert any("Validation error" in rec.getMessage() for rec in caplog.records)


@pytest_asyncio.fixture
async def client_for_validation():
    from tests.api_helpers import bellek_istemcisi

    async with bellek_istemcisi() as c:
        yield c


async def test_an_exception_that_quotes_a_row_is_logged_by_class_not_message(monkeypatch, caplog, tmp_path):
    """The reader raises with the cell in its message; the agent, its tracing wrapper and the 500 handler log it."""
    from starlette.requests import Request

    from app.agents import data_ingestion
    from app.agents.state import AgentRunConfig
    from app.main import global_unhandled_exception_handler

    def detector_breaks(*_a: Any, **_k: Any):
        raise ValueError(f"cannot read {ROW} {AMOUNT}")

    monkeypatch.setattr(data_ingestion.ParserRegistry, "detect", detector_breaks)
    path = tmp_path / "metin.csv"
    path.write_text("serbest metin, tablo yok\nikinci satir\n", encoding="utf-8")
    caplog.set_level(logging.DEBUG)
    result = await data_ingestion.run_data_ingestion({"file_path": str(path), "file_type": "csv", "job_id": "j1"}, AgentRunConfig())
    assert result.ok is False, (result.detail, [r.getMessage() for r in caplog.records][-5:])
    scope = {"type": "http", "method": "POST", "path": "/api/v1/upload", "headers": [], "query_string": b""}
    response = await global_unhandled_exception_handler(Request(scope), ValueError(f"cannot read {ROW} {AMOUNT}"))
    assert response.status_code == 500
    assert leaks(caplog) == []
    said = [r.getMessage() for r in caplog.records]
    assert any("Data ingestion failed" in m and "ValueError" in m for m in said), (result.detail, said[-6:])
    assert any("CRITICAL UNHANDLED ERROR" in m and "ValueError" in m for m in said)
