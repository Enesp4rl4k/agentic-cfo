"""Prova 8: rahatlatıcı başlık, okunan satır sayısı, kırık zincir açıklaması, karar geçmişi, geri alma, PDF tekrar yükleme.

Rakamlar elle yazıldı. Saat testte 2026-11-25'e sabit (`tests/conftest.py`).
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio

from app.services.cash_radar import compute_cash_radar
from app.services.decision_history_question import question_answer
from app.services.ingest.summary import ingest_summary, rows_read
from app.services.monday_sentences import _generate_deterministic_sentences
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement_meta as _stmt
from tests.radar_helpers import upload
from tests.test_cash_radar import _sale as _fatura
from tests.test_cash_radar import _upload as _belge
from tests.test_ingest import _login

ANCHOR = date(2026, 11, 25)
IBAN_A = "iban:TR640006200012345678901234"
IBAN_B = "iban:TR330006100519786457841326"


@pytest_asyncio.fixture
async def radar_client():
    async with bellek_istemcisi() as c:
        yield c


def _sale(due: str) -> dict[str, Any]:
    return _fatura("F-1", 5_000_00, due, issued="2026-11-10")


# --- 3. the comforting headline --------------------------------------------------------------------------------

async def test_a_route_built_from_the_statement_alone_is_not_called_clear_on_evidence_of_the_future(radar_client):
    _, org_id, _ = await kullanici(radar_client, "p8h1@example.com")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-24", 1_000_00, 100_000_00, identity=IBAN_A), filename="a.csv")
    async with radar_client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    assert radar.verdict["state"] == "clear" and radar.entered_items == 0
    assert radar.verdict["evidence"] == "history"


async def test_a_route_with_an_entered_invoice_is_still_partial_while_rent_payroll_and_tax_are_missing(radar_client):
    _, org_id, _ = await kullanici(radar_client, "p8h2@example.com")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-24", 1_000_00, 100_000_00, identity=IBAN_A), filename="a.csv")
    await _belge(radar_client, org_id, _sale("2026-12-01"))
    async with radar_client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    assert radar.entered_items == 1 and radar.verdict["evidence"] == "partial"  # prova 9: one invoice is not rent, payroll and tax


def test_the_monday_briefing_does_not_say_no_movement_is_expected_when_nothing_was_entered():
    base = {
        "net_change_cents": 0, "end_balance_cents": 610_490_35, "starting_cash_cents": 610_490_35, "approaching_title": "",
        "approaching_amount_cents": 0, "approaching_date": None, "action_title": "", "action_detail": "", "action_amount_cents": 0,
    }
    legacy = _generate_deterministic_sentences(**base)
    assert "Radardaki kalemlere göre bu hafta kasada büyük bir hareket görünmüyor" in legacy[0] and "Radardaki kalemlerle bu hafta nakit açığı görünmüyor" in legacy[2]
    s1, _, s3 = _generate_deterministic_sentences(**base, history_only=True)
    assert "Radardaki kalemlere göre bu hafta kasada büyük bir hareket görünmüyor" not in s1 and "girilmiş bir ödeme ya da alacak yok" in s1
    assert "Radardaki kalemlerle bu hafta nakit açığı görünmüyor" not in s3 and "kira, maaş, vergi gibi ödemeler girilirse tablo değişir" in s3


# --- 4b / 5. a text statement: rows read, and why a broken chain waits ------------------------------------------

def _pdf(path: Path, lines: list[str]) -> None:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((40, 60 + 16 * i), line, fontsize=10)
    doc.save(str(path))


BROKEN = [
    "KIRIK ZINCIR TEST BANKASI", "HESAP HAREKETLERI", "Hesap Sahibi: DENEME TEST DEFTER LTD.", "Para Birimi: TL",
    "Tarih Aciklama Tutar Bakiye",
    "02.12.2026  GIRIS 1  1.000,00  31.000,00", "03.12.2026  CIKIS 1  500,00  30.500,00",
    "04.12.2026  GIRIS 2  2.000,00  32.500,00", "05.12.2026  CIKIS 2 (KIRIK)  300,00  32.100,00",
    "06.12.2026  GIRIS 3 (KIRIK?)  400,00  32.600,00", "07.12.2026  CIKIS 3  100,00  32.500,00",
    "08.12.2026  GIRIS 4  50,00  32.550,00",
]


async def _read_pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> dict[str, Any]:
    from app.agents.data_ingestion import run_data_ingestion
    from app.agents.state import AgentRunConfig

    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban(_org: Any) -> str | None:
        return "TRY"

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    yol = tmp_path / "ekstre.pdf"
    _pdf(yol, lines)
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": "pdf", "job_id": "j"}, AgentRunConfig())
    return sonuc.patch or {}


async def test_a_pdf_of_seven_movements_reads_seven_rows_not_thirteen_lines(tmp_path, monkeypatch):
    patch = await _read_pdf(tmp_path, monkeypatch, BROKEN)
    counts = patch["ingest_counts"]
    assert counts["read"] == 13 and counts["emitted"] == 7           # title, address and header lines are lines, not rows
    assert rows_read(counts) == 7
    summary = ingest_summary([], {"new": 7, "already_waiting": 0}, counts)
    assert summary["rows_read"] == 7 and summary["summary"].startswith("7 satır okundu")


async def test_a_broken_balance_chain_names_the_row_where_it_breaks_once_for_the_whole_file(tmp_path, monkeypatch):
    patch = await _read_pdf(tmp_path, monkeypatch, BROKEN)
    held = patch["held_transactions"]
    assert len(held) == 7 and not patch.get("transactions")          # the cautious behaviour stays: nothing books
    question = next(r["direction_question"] for r in held if r.get("direction_question"))
    assert question["note"] == (
        "Bakiye zinciri 05.12.2026 tarihli “CIKIS 2 (KIRIK)” satırında tutmuyor; bu dosyanın satırları bu yüzden bekliyor."
    )
    assert question["chain_break"]["index"] == 3


async def test_a_file_with_no_balances_keeps_the_generic_sentence(tmp_path, monkeypatch):
    from app.parsers.chain_break import GENERIC, no_signal

    assert no_signal([{"amount_cents": 100, "description": "x"}, {"amount_cents": 200, "description": "y"}]) == (GENERIC, None)


# --- 6. the decision history says what was asked and what was chosen ---------------------------------------------

def test_a_decision_is_written_with_its_question_and_the_answer_chosen():
    assert question_answer("account_identity", "different", {"name_a": "kuzey.csv", "name_b": "g1.csv"}) == (
        "Bu ekstreler aynı banka hesabına mı ait? (kuzey.csv / g1.csv)",
        "Farklı hesaplar: bakiyeleri ayrı hesap olarak sayıldı",
    )
    assert question_answer("duplicate_resolution", "same_document", None) == (
        "Bu satır, başka bir yüklemedeki satırın aynısı mı?", "Evet, aynı kayıt: ikinci kez sayılmadı",
    )
    assert question_answer("duplicate_resolution", "kept_separate", None)[1] == "Hayır, ayrı bir kayıt: toplamlarda sayıldı"
    assert question_answer("owner_statement", "recorded", None) == (None, None)       # a kind that asks nothing invents nothing


async def test_the_history_rows_and_the_export_carry_question_and_answer(radar_client):
    from app.services.decision_history_export import HEADERS, build_csv

    headers, org_id, _ = await kullanici(radar_client, "p8k1@example.com")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-18", 5_000_00, 40_000_00, identity=IBAN_B), filename="b.csv")
    await upload(radar_client, org_id, meta=_stmt("2026-11-22", "2026-11-24", 1_000_00, 750_00), filename="adsiz.csv")
    async with radar_client._maker() as db:
        from app.services.bank_accounts import proven_balances

        q = (await proven_balances(db, org_id))["questions"][0]
    res = await radar_client.post("/api/v1/held-rows/account-questions/answer", headers=headers, json={
        "answer": "different", "job_ids_a": q["job_ids_a"], "job_ids_b": q["job_ids_b"],
    })
    assert res.status_code == 200
    rows = (await radar_client.get("/api/v1/decision-history", headers=headers)).json()["data"]
    mine = [r for r in rows if r["kind"] == "account_identity"]
    assert mine and mine[0]["question"].startswith("Bu ekstreler aynı banka hesabına mı ait?")
    assert mine[0]["answer"].startswith("Farklı hesaplar")
    assert "Soru" in HEADERS and "Seçilen yanıt" in HEADERS
    assert "Farklı hesaplar: bakiyeleri" in build_csv(
        [{**r, "decided_at": datetime.fromisoformat(r["decided_at"].replace("Z", "+00:00"))} for r in mine],
        {},
    ).decode("utf-8-sig")


# --- 6b. taking an account answer back ----------------------------------------------------------------------------

async def test_taking_an_answer_back_reopens_the_question_and_the_figures_return(radar_client):
    headers, org_id, _ = await kullanici(radar_client, "p8u1@example.com")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-20", 1_000_00, 610_490_35, identity=IBAN_A), filename="kuzey.csv")
    await upload(radar_client, org_id, meta=_stmt("2026-09-01", "2026-11-19", 1_000_00, 30_000_00, identity=IBAN_B), filename="b.csv")
    await upload(radar_client, org_id, meta=_stmt("2026-11-22", "2026-11-24", 1_000_00, 750_00), filename="adsiz.csv")

    async def cash() -> tuple[int | None, int]:
        async with radar_client._maker() as db:
            r = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
        return r.starting_cash_cents, len(r.account_questions)

    before = await cash()
    assert before == (610_490_35 + 30_000_00, 1)
    async with radar_client._maker() as db:
        from app.services.bank_accounts import proven_balances

        q = (await proven_balances(db, org_id))["questions"][0]
    await radar_client.post("/api/v1/held-rows/account-questions/answer", headers=headers, json={
        "answer": "different", "job_ids_a": q["job_ids_a"], "job_ids_b": q["job_ids_b"],
    })
    assert await cash() == (610_490_35 + 30_000_00 + 750_00, 0)
    rows = (await radar_client.get("/api/v1/decision-history", headers=headers)).json()["data"]
    current = [r for r in rows if r["kind"] == "account_identity" and not r["superseded_by_id"]]
    assert len(current) == 2                                       # the file's answer reached both accounts it could be
    res = await radar_client.post("/api/v1/held-rows/account-questions/undo", headers=headers, json={"decision_id": current[0]["id"]})
    assert res.status_code == 200 and res.json()["data"]["withdrawn"] == 2
    assert await cash() == before                                  # the question is open and the figures are the old ones
    again = await radar_client.post("/api/v1/held-rows/account-questions/undo", headers=headers, json={"decision_id": current[0]["id"]})
    assert again.status_code == 422                                # already taken back


async def test_another_companys_answer_cannot_be_taken_back(radar_client):
    headers, _, _ = await kullanici(radar_client, "p8u2@example.com")
    res = await radar_client.post("/api/v1/held-rows/account-questions/undo", headers=headers, json={"decision_id": "yok"})
    assert res.status_code == 422


# --- 7. the same PDF uploaded twice ---------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_the_same_pdf_uploaded_twice_is_said_to_be_a_repeat(client, tmp_path):
    h = await _login(client, "p8pdf@example.com")
    yol = tmp_path / "ekstre.pdf"
    _pdf(yol, BROKEN)
    pdf = yol.read_bytes()

    async def gonder(name: str) -> dict[str, Any]:
        r = await client.post("/api/v1/veri/ekle", files=[("files", (name, pdf, "application/pdf"))], headers=h)
        assert r.status_code in (200, 201), r.text
        return r.json()["data"]["dosyalar"][0]

    first = await gonder("kirik.pdf")
    assert first["durum"] == "eklendi" and "daha önce yüklenmişti" not in first["mesaj"]
    second = await gonder("kirik-kopya.pdf")
    assert second["durum"] == "eklendi" and "daha önce yüklenmişti (kirik.pdf" in second["mesaj"]
    assert second["tekrar_yukleme"]["job_id"] == first["job_id"]
