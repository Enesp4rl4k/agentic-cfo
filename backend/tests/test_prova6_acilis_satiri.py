"""Pilot rehearsal 6 (2026-12-18), finding 1: an opening / carry-over line written in the amount column is no movement.

u3b: "Acilis Bakiyesi" 41.240,00 in Alacak, balance 41.240,00 -> inflow was 61.860 instead of 20.620.
u14: "Devreden Bakiye" 49.050,00 in Borç, balance 49.050,00 -> outflow was 61.314,95 instead of 12.264,95.
Every total below is worked out by hand from the file.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.services.ingest.hold import row_reasons

FIX = Path(__file__).parent / "fixtures" / "prova6"
HEAD = "Tarih;Açıklama;Borç;Alacak;Bakiye"


async def oku(metin: str | bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ad: str = "ekstre.csv") -> dict[str, Any]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban(_org: Any) -> str | None:
        return "TRY"

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    yol = tmp_path / ad
    yol.write_bytes(metin if isinstance(metin, bytes) else metin.encode("utf-8"))
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": "csv", "job_id": "j"}, AgentRunConfig())
    p = sonuc.patch or {}
    kabul, bekleyen = list(p.get("transactions") or []), list(p.get("held_transactions") or [])
    return {
        "kabul": kabul, "bekleyen": bekleyen, "sayim": p.get("ingest_counts") or {},
        "giris": sum(r["amount_cents"] for r in kabul if r["type"] == "income"),
        "cikis": sum(r["amount_cents"] for r in kabul if r["type"] == "expense"),
    }


def satirlar(*s: str) -> str:
    return "\n".join([HEAD, *s]) + "\n"


async def test_u3b_acilis_alacak_sutununda_hareket_sayilmaz(tmp_path, monkeypatch):
    s = await oku((FIX / "acilis_alacak_sutununda.csv").read_bytes(), tmp_path, monkeypatch)
    # hand: in 8.248 + 12.372 = 20.620,00; out 2.062 + 5.157,06 + 3.093 = 10.312,06 (the 41.240 is the opening balance)
    assert (s["giris"], s["cikis"]) == (2_062_000, 1_031_206)
    assert len(s["kabul"]) == 5 and s["bekleyen"] == []
    satir = s["sayim"]["summary_lines"]
    assert [x["description"] for x in satir] == ["Acilis Bakiyesi"]
    assert "41.240,00" in satir[0]["reason"] and "hareket sayılmadı" in satir[0]["reason"]
    assert s["sayim"]["summary_skipped"] == 1 and not s["sayim"]["unaccounted"]


async def test_u14_devreden_borc_sutununda_hareket_sayilmaz(tmp_path, monkeypatch):
    s = await oku((FIX / "devreden_borc_sutununda.csv").read_bytes(), tmp_path, monkeypatch)
    # hand: in 9.810 + 14.715 = 24.525,00; out 2.452,50 + 6.133,70 + ... = 12.264,95 (the 49.050 is the opening balance)
    assert (s["giris"], s["cikis"]) == (2_452_500, 1_226_495)
    assert s["bekleyen"] == [] and [x["description"] for x in s["sayim"]["summary_lines"]] == ["Devreden Bakiye"]


async def test_gercek_ilk_yatirma_bos_hesaba_sorulur_ve_hicbir_sey_sayilmaz(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.12.2026;Tahsilat Alfa;;5.000,00;5.000,00", "02.12.2026;Odeme Beta;1.200,00;;3.800,00",
        "03.12.2026;Tahsilat Gama;;2.000,00;5.800,00", "04.12.2026;Odeme Delta;300,00;;5.500,00",
    ), tmp_path, monkeypatch)
    # the first deposit (5.000) waits for its question; the rest is counted: in 2.000, out 1.200 + 300
    assert (s["giris"], s["cikis"]) == (200_000, 150_000)
    assert [r["description"] for r in s["bekleyen"]] == ["Tahsilat Alfa"]
    assert s["bekleyen"][0]["hold_reasons"] == ["opening_or_deposit"]
    assert s["sayim"]["summary_skipped"] == 0


async def test_ortadaki_devir_satiri_hareket_degildir(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.11.2026;Devir Bakiye;;;30.000,00", "05.11.2026;Tahsilat Alfa;;4.000,00;34.000,00",
        "10.11.2026;Odeme Beta;1.000,00;;33.000,00", "28.11.2026;Tahsilat Gama;;8.000,00;41.000,00",
        "01.12.2026;Önceki dönem devri;;41.000,00;41.000,00", "03.12.2026;Odeme Delta;2.500,00;;38.500,00",
        "09.12.2026;Tahsilat Eps;;1.500,00;40.000,00",
    ), tmp_path, monkeypatch)
    # hand: in 4.000 + 8.000 + 1.500 = 13.500; out 1.000 + 2.500 = 3.500
    assert (s["giris"], s["cikis"]) == (1_350_000, 350_000) and s["bekleyen"] == []
    assert [x["description"] for x in s["sayim"]["summary_lines"]] == ["Devir Bakiye", "Önceki dönem devri"]


async def test_en_yeni_ustte_devir_son_satirdir(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "05.12.2026;Odeme Delta;3.093,00;;51.547,94", "04.12.2026;Tahsilat Gama;;12.372,00;54.640,94",
        "03.12.2026;Odeme Beta;5.157,06;;42.268,94", "02.12.2026;Odeme Alfa;2.062,00;;47.426,00",
        "01.12.2026;Tahsilat Eps;;8.248,00;49.488,00", "01.12.2026;Acilis Bakiyesi;;41.240,00;41.240,00",
    ), tmp_path, monkeypatch)
    assert (s["giris"], s["cikis"]) == (2_062_000, 1_031_206) and s["bekleyen"] == []
    assert [x["description"] for x in s["sayim"]["summary_lines"]] == ["Acilis Bakiyesi"]


async def test_en_yeni_ustte_gercek_ilk_yatirma_sorulur(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "05.12.2026;Odeme Delta;3.093,00;;51.547,94", "04.12.2026;Tahsilat Gama;;12.372,00;54.640,94",
        "03.12.2026;Odeme Beta;5.157,06;;42.268,94", "02.12.2026;Odeme Alfa;2.062,00;;47.426,00",
        "01.12.2026;Tahsilat Eps;;8.248,00;49.488,00", "01.12.2026;Tahsilat Ilk;;41.240,00;41.240,00",
    ), tmp_path, monkeypatch)
    assert [r["description"] for r in s["bekleyen"]] == ["Tahsilat Ilk"]
    assert (s["giris"], s["cikis"]) == (2_062_000, 1_031_206)


async def test_bir_kurus_yanlis_devir_satiri_tahmin_edilmez(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.12.2026;Acilis Bakiyesi;;41.240,00;41.240,01", "01.12.2026;Tahsilat Eps;;8.248,00;49.488,01",
        "02.12.2026;Odeme Alfa;2.062,00;;47.426,01",
    ), tmp_path, monkeypatch)
    # neither the carry-over nor a deposit: it waits, and the two real rows are counted
    assert [r["description"] for r in s["bekleyen"]] == ["Acilis Bakiyesi"]
    assert (s["giris"], s["cikis"]) == (824_800, 206_200)
    assert s["sayim"]["summary_skipped"] == 0


async def test_borc_sutunundaki_ilk_satir_cikis_diye_sorulur(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.12.2026;Kira odemesi;5.000,00;;5.000,00", "02.12.2026;Tahsilat Alfa;;2.000,00;7.000,00",
        "03.12.2026;Odeme Beta;1.000,00;;6.000,00",
    ), tmp_path, monkeypatch)
    assert s["bekleyen"][0]["hold_reasons"] == ["opening_or_withdrawal"]
    assert (s["giris"], s["cikis"]) == (200_000, 100_000)


async def test_dogru_dosyalar_yeni_soru_cikarmaz(tmp_path, monkeypatch):
    # first row's amount is NOT its balance: an ordinary statement, nothing new is asked
    s = await oku(satirlar(
        "01.12.2026;Tahsilat Alfa;;5.000,00;15.000,00", "02.12.2026;Odeme Beta;1.200,00;;13.800,00",
        "03.12.2026;Tahsilat Gama;;2.000,00;15.800,00",
    ), tmp_path, monkeypatch)
    assert s["bekleyen"] == [] and (s["giris"], s["cikis"]) == (700_000, 120_000)


def test_soru_cumlesi_duz_turkce_ve_emir_degil():
    for kod in ("opening_or_deposit", "opening_or_withdrawal", "opening_or_movement"):
        from app.services.held_rows import REASON_TEXT

        assert REASON_TEXT[kod].startswith("Bu satır dönem başı devir bakiyesi mi, yoksa gerçek bir ")
        assert REASON_TEXT[kod].endswith("?")
    assert row_reasons({"opening_question": True, "type": "income", "currency": "TRY", "confidence": 0.95,
                        "amount_cents": 1, "transaction_date": "2026-12-01"}) == ["opening_or_deposit"]
