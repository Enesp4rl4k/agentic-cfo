"""Pilot rehearsal 7, finding 4: page totals / carry lines the balance chain proves moved no money are skipped, with a reason.

f2: "Sayfa Toplamı" (debit AND credit written, balance unchanged), "Nakli Yekûn" (no amount, balance unchanged), "Genel Toplam".
By hand: in 7.205 + 2.882 + 15.851 = 25.938,00; out 1.801,25 + 904,23 + 578,20 = 3.283,68.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig

FIX = Path(__file__).parent / "fixtures" / "prova7"
HEAD = "Tarih;Açıklama;Borç;Alacak;Bakiye"
HEAD_BAKIYESIZ = "Tarih;Açıklama;Borç;Alacak"


async def oku(metin: str | bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    async def taban(_org: Any) -> str | None:
        return "TRY"

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    yol = tmp_path / "ekstre.csv"
    yol.write_bytes(metin if isinstance(metin, bytes) else metin.encode("utf-8"))
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": "csv", "job_id": "j"}, AgentRunConfig())
    p = sonuc.patch or {}
    kabul, bekleyen = list(p.get("transactions") or []), list(p.get("held_transactions") or [])
    return {
        "kabul": kabul, "bekleyen": bekleyen, "sayim": p.get("ingest_counts") or {},
        "giris": sum(r["amount_cents"] for r in kabul if r["type"] == "income"),
        "cikis": sum(r["amount_cents"] for r in kabul if r["type"] == "expense"),
    }


def satirlar(*s: str, head: str = HEAD) -> str:
    return "\n".join([head, *s]) + "\n"


async def test_f2_sayfa_toplami_nakli_yekun_genel_toplam_atlanir(tmp_path, monkeypatch):
    s = await oku((FIX / "f2-sayfa-toplami-nakli-yekun.csv").read_bytes(), tmp_path, monkeypatch)
    assert (s["giris"], s["cikis"]) == (2_593_800, 328_368)
    assert s["bekleyen"] == [] and len(s["kabul"]) == 6
    satir = s["sayim"]["summary_lines"]
    assert [x["description"] for x in satir] == ["Sayfa Toplamı", "Nakli Yekûn", "Genel Toplam"]
    assert all("hareket sayılmadı" in x["reason"] for x in satir)
    assert s["sayim"]["summary_skipped"] == 3 and not s["sayim"]["unaccounted"]


async def test_bakiye_degisiyorsa_sayfa_toplami_atlanmaz_sorulur(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.12.2026;Tahsilat Alfa;;1.000,00;11.000,00", "02.12.2026;Odeme Beta;300,00;;10.700,00",
        "03.12.2026;Sayfa Toplamı;300,00;1.000,00;11.400,00", "04.12.2026;Odeme Gama;100,00;;11.300,00",
    ), tmp_path, monkeypatch)
    assert "Sayfa Toplamı" not in [x["description"] for x in s["sayim"].get("summary_lines", [])]
    assert "Sayfa Toplamı" in [r["description"] for r in s["bekleyen"]]


async def test_bakiye_sutunu_yoksa_sayfa_toplami_atlanmaz(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.12.2026;Tahsilat Alfa;;1.000,00", "02.12.2026;Odeme Beta;300,00;",
        "03.12.2026;Sayfa Toplamı;300,00;1.000,00", head=HEAD_BAKIYESIZ,
    ), tmp_path, monkeypatch)
    assert s["sayim"]["summary_skipped"] == 0
    assert "Sayfa Toplamı" in [r["description"] for r in s["bekleyen"]]


async def test_toplam_ile_baslayan_gercek_islemler_etkilenmez(tmp_path, monkeypatch):
    s = await oku(satirlar(
        "01.12.2026;Tahsilat Alfa;;5.000,00;15.000,00", "02.12.2026;Toplam fatura ödemesi;700,00;;14.300,00",
        "03.12.2026;Genel Giderler Ödemesi;1.300,00;;13.000,00", "04.12.2026;Nakli Yekûn Ltd Odeme;200,00;;12.800,00",
    ), tmp_path, monkeypatch)
    assert s["sayim"]["summary_skipped"] == 0 and s["bekleyen"] == []
    assert (s["giris"], s["cikis"]) == (500_000, 220_000)
