"""A file nothing can be read from ends failed and explained, before any model is asked; it is never held for approval."""
from __future__ import annotations

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.services.ingest import tablo_kontrol as tk

WRONG = "Ad;Soyad;Şehir\nAli;Veli;Ankara\nAyşe;Can;İzmir\n"


def test_names_without_any_financial_column_are_refused():
    found = tk.okunamayan(WRONG)
    assert found is not None and found.code == tk.NO_DATE_AMOUNT_COLUMNS
    assert found.headers == ["Ad", "Soyad", "Şehir"] and found.rows == 2
    assert "Ad, Soyad, Şehir" in found.message() and "tarih" in found.message()


@pytest.mark.parametrize("text", [
    "Gün;Değer\n05.01.2026;1.234,50\n",            # a date and an amount under unusual names
    "Bir;İki\nx;1.250,00\ny;300,00\n",               # an amount column, no header says so
    "Tarih,Tutar\n01.01.2026,5\n",                   # named as expected
    "Rapor başlığı;;\nTarih;Açıklama;Tutar\n01.01.2026;Kira;-1.000,00\n",  # a title row before the header
    "yalnızca düz metin\nikinci satır",              # not a table: other readers decide
])
def test_a_table_that_could_hold_a_transaction_goes_on(text):
    assert tk.okunamayan(text) is None


def test_a_header_with_no_rows_is_refused_with_its_own_code():
    found = tk.okunamayan("Tarih;Tutar;Açıklama\n")
    assert found is not None and found.code == tk.NO_DATA_ROWS and found.rows == 0


def _run(tmp_path, text, monkeypatch, llm=None):
    path = tmp_path / "f.csv"
    path.write_text(text, encoding="utf-8")
    calls: list[str] = []

    async def fake(raw_text, settings):
        calls.append(raw_text)
        return llm or []

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", fake)
    import asyncio

    result = asyncio.run(run_data_ingestion({"file_path": str(path), "file_type": "csv", "job_id": "j"}, AgentRunConfig()))
    return result, calls


def test_the_refusal_is_a_finished_result_and_no_model_is_called(tmp_path, monkeypatch):
    result, calls = _run(tmp_path, WRONG, monkeypatch)
    assert calls == []                                   # nothing was sent to the model
    assert result.ok is False and result.needs_review is False and result.halt is True
    assert result.patch["unreadable"]["code"] == tk.NO_DATE_AMOUNT_COLUMNS
    assert not (result.patch.get("transactions"))


def test_a_model_that_reads_nothing_is_an_explained_failure_not_a_hold(tmp_path, monkeypatch):
    # Date and amount are present (so the table check lets it through) but the model returns no transaction.
    result, calls = _run(tmp_path, "Gün;Değer\nbelirsiz;yok\n05.01.2026;xx\n", monkeypatch, llm=[])
    assert len(calls) == 1
    assert result.ok is False and result.needs_review is False
    assert result.patch["unreadable"]["code"] == tk.NO_TRANSACTIONS_READ


def test_the_pipeline_node_does_not_hold_a_refused_file(tmp_path, monkeypatch):
    import asyncio

    from app.agents.orchestrator import node_data_ingestion

    path = tmp_path / "f.csv"
    path.write_text(WRONG, encoding="utf-8")
    state = {"file_path": str(path), "file_type": "csv", "job_id": "j", "logs": []}
    out = asyncio.run(node_data_ingestion(state, {"configurable": {}}))
    assert out["halted"] is True and out["awaiting_review"] is False and out["unreadable"]["code"] == tk.NO_DATE_AMOUNT_COLUMNS


# ── The real worker, the real API ─────────────────────────────────────────────

import pytest_asyncio

import app.database as database
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi, kullanici


@pytest_asyncio.fixture
async def ortam(monkeypatch, tmp_path):
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: c._maker)
        monkeypatch.setattr(database, "session_factory", lambda: c._maker)
        monkeypatch.setattr(database, "engine", lambda: None)

        async def llm_yok(raw_text, settings):
            return []

        monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", llm_yok)
        yield c, tmp_path
        await arka_plan_bitsin()


async def _upload(client, tmp_path, org_id, text):
    from app.models.analysis_job import AnalysisJob, JobStatus

    path = tmp_path / "wrongcols.csv"
    path.write_text(text, encoding="utf-8")
    async with client._maker() as db:
        job = AnalysisJob(filename="wrongcols.csv", file_path=str(path), file_type="csv", org_id=org_id, status=JobStatus.PENDING)
        db.add(job)
        await db.commit()
        return job.id


async def test_a_file_with_no_financial_columns_ends_failed_and_is_never_waiting_for_approval(ortam):
    from sqlalchemy import func, select

    from app.models.analysis_job import AnalysisJob
    from app.models.transaction import Transaction
    from app.worker import run_cfo_analysis

    client, tmp_path = ortam
    headers, org_id, _ = await kullanici(client, "kolon@example.com")
    job_id = await _upload(client, tmp_path, org_id, WRONG)
    out = await run_cfo_analysis({}, job_id)
    assert out["ok"] is False and out["unreadable"] == tk.NO_DATE_AMOUNT_COLUMNS

    async with client._maker() as db:
        job = await db.get(AnalysisJob, job_id)
        assert job.status == "failed" and job.awaiting_review is False
        assert "Ad, Soyad, Şehir" in job.error_message and "LLM" not in job.error_message
        assert not (await db.scalar(select(func.count()).select_from(Transaction).where(Transaction.job_id == job_id)))

    status = (await client.get(f"/api/v1/analysis/{job_id}", headers=headers)).json()["data"]
    assert status["status"] == "failed" and status["unreadable"]["headers"] == ["Ad", "Soyad", "Şehir"]
    assert (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"] == []
    assert (await client.post(f"/api/v1/analysis/{job_id}/approve", headers=headers)).status_code == 409
    assert (await client.get(f"/api/v1/analysis/{job_id}/decision-packet", headers=headers)).status_code == 409
    assert (await client.get(f"/api/v1/dashboard/{job_id}", headers=headers)).status_code != 200
    summary = (await client.get("/api/v1/ledger/summary", headers=headers)).json()["data"]
    assert not summary.get("rows")                       # nothing reached the company's ledger


async def test_a_held_analysis_with_no_row_cannot_be_approved_and_is_not_counted(ortam):
    from app.models.analysis_job import AnalysisJob, JobStatus

    client, _ = ortam
    headers, org_id, _ = await kullanici(client, "bos@example.com")
    async with client._maker() as db:
        job = AnalysisJob(filename="eski.csv", file_path="x", file_type="csv", org_id=org_id,
                          status=JobStatus.AWAITING_REVIEW, awaiting_review=True,
                          result_metadata={"ingest": {"processed": 0, "held": 0}},
                          logs=[{"step": "data_ingestion", "ok": False, "detail": "LLM returned no transactions from the document.", "confidence": 0.4}])
        db.add(job)
        await db.commit()
        job_id = job.id
    listed = (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"]
    assert [(a["id"], a["can_approve"]) for a in listed] == [(job_id, False)]
    refused = await client.post(f"/api/v1/analysis/{job_id}/approve", headers=headers)
    assert refused.status_code == 409 and "onaylanacak" in refused.text
    setup = (await client.get("/api/v1/baslangic", headers=headers)).json()["data"]
    assert setup["analizler"]["onay_bekleyen"] == 0 and setup["onay_bekleyen"] == []


async def _validate_and_upload(client, headers, text, force=False):
    res = await client.post(
        f"/api/v1/data-quality/validate-and-upload?force={'true' if force else 'false'}",
        files={"file": ("f.csv", text.encode("utf-8"), "text/csv")}, headers=headers,
    )
    assert res.status_code == 200, res.text
    return res.json()["data"]


async def test_the_upload_page_refuses_such_a_file_like_an_empty_one_even_when_forced(ortam):
    client, _ = ortam
    headers, _org, _ = await kullanici(client, "yukle@example.com")
    for force in (False, True):
        data = await _validate_and_upload(client, headers, WRONG, force)
        assert data["job_id"] is None and data["started"] is False
        assert data["validation"]["health_score"] == 0 and "Ad, Soyad, Şehir" in data["validation"]["summary"]
        assert "tarih ve tutar" in data["blocked_reason"] and "force" not in data["blocked_reason"]
    header_only = await _validate_and_upload(client, headers, "Tarih;Tutar;Açıklama\n")
    assert header_only["job_id"] is None and header_only["validation"]["health_score"] == 0


async def test_a_date_and_an_amount_under_unusual_names_still_start_an_analysis(ortam):
    client, _ = ortam
    headers, _org, _ = await kullanici(client, "alisilmadik@example.com")
    data = await _validate_and_upload(client, headers, "Gün;Değer\n05.01.2026;1.234,50\n06.01.2026;-300,00\n")
    assert data["job_id"] is not None


# ── Finding 16: one list of formats, and a 500 a customer can act on ──────────

def test_the_upload_page_names_exactly_the_formats_the_server_accepts():
    import re
    from pathlib import Path

    from app.config import get_settings
    from app.services.upload_service import ALLOWED_EXTENSIONS

    source = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "upload-formats.ts"
    if not source.exists():
        pytest.skip("frontend sources are not checked out")
    text = source.read_text(encoding="utf-8")
    listed = re.search(r"UPLOAD_EXTENSIONS = \[(.*?)\]", text, re.S).group(1)
    assert set(re.findall(r'"\.(\w+)"', listed)) == set(ALLOWED_EXTENSIONS)
    assert int(re.search(r"UPLOAD_MAX_MB = (\d+)", text).group(1)) == get_settings().max_upload_size_mb
    page = (source.parent.parent / "app" / "(dashboard)" / "upload" / "page.tsx").read_text(encoding="utf-8")
    assert ".csv, .txt, .tsv" not in page


async def test_an_unexpected_error_speaks_to_a_customer_and_keeps_its_reference(monkeypatch):
    from httpx import ASGITransport, AsyncClient

    import app.main as main

    async def boom():
        raise RuntimeError("secret internal detail")

    main.app.add_api_route("/__boom", boom)
    monkeypatch.setattr(main.get_settings(), "support_contact", "destek@ornek.com")
    try:
        async with AsyncClient(transport=ASGITransport(app=main.app, raise_app_exceptions=False), base_url="http://test") as c:
            res = await c.get("/__boom")
    finally:  # the route guards read the real route table
        main.app.router.routes[:] = [r for r in main.app.router.routes if getattr(r, "path", "") != "/__boom"]
    body = res.json()
    assert res.status_code == 500
    assert "sistem yöneticisi" not in body["error"] and "secret" not in body["error"]
    assert "tekrar deneyin" in body["error"] and "destek@ornek.com" in body["error"]
    assert body["request_id"] and body["request_id"] in body["error"]


async def test_a_held_analysis_that_does_not_record_zero_rows_is_never_judged_empty(ortam):
    """The gate holds runs that have rows; a record that says nothing about rows is not a zero-row analysis."""
    from app.models.analysis_job import AnalysisJob, JobStatus

    client, _ = ortam
    headers, org_id, _ = await kullanici(client, "satirli@example.com")
    async with client._maker() as db:
        job = AnalysisJob(filename="a.csv", file_path="x", file_type="csv", org_id=org_id,
                          status=JobStatus.AWAITING_REVIEW, awaiting_review=True, min_confidence=0.6)
        db.add(job)
        await db.commit()
        job_id = job.id
    assert (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"][0]["can_approve"] is True
    assert (await client.get(f"/api/v1/analysis/{job_id}/decision-packet", headers=headers)).status_code == 200


async def test_a_refused_file_is_not_counted_and_a_failed_job_is_given_back_once(ortam):
    from app.services.usage_meter import get_monthly_usage, meter_upload
    from app.worker import run_cfo_analysis

    client, tmp_path = ortam
    headers, org_id, _ = await kullanici(client, "kota@example.com")

    async def used():
        async with client._maker() as s:
            return await get_monthly_usage(org_id, "upload", s)

    # Refused before any job exists (the upload page): nothing was counted.
    data = await _validate_and_upload(client, headers, WRONG)
    assert data["job_id"] is None and await used() == 0

    # A job that was counted when it arrived and then ends "no financial columns": given back, once.
    job_id = await _upload(client, tmp_path, org_id, WRONG)
    async with client._maker() as s:
        await meter_upload(s, org_id, job_id)
    assert await used() == 1
    await run_cfo_analysis({}, job_id)
    assert await used() == 0
    await run_cfo_analysis({}, job_id)   # a rerun of a failed job returns nothing more
    assert await used() == 0
