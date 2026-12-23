"""Ekran denemesi 23 Aralık: önizlemenin rakamları kendi söylediği şeyle tutmalı.

Yanıtlanmamış satır hiçbir toplama girmez (bulgu 7), sayılar tek hesaptan gelir (bulgu 5), bakiye sütunlu ekstrede kapanış
bakiyesi onaydan önce karşılaştırılabilir (bulgu 14b), tahmin "tahmini" diye söylenir (bulgu 3). Dosyalar üretilmiştir.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.api.veri_onizleme import onizle
from app.config import get_settings
from app.services.ingest.ekle import Sahip
from app.services.monday_sentences import _generate_deterministic_sentences
from tests.test_ledger_category_correction import _org
from tests.test_prova7_cift_sayim import IBAN, _upload


@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)
    monkeypatch.setattr("app.services.ingest.table.business_today", lambda: date(2026, 12, 28))


def ekstre(satirlar: list[str], basliklar: str = "Tarih;Açıklama;Borç;Alacak;Bakiye", iban: str = "") -> bytes:
    ust = ["ORNEK TEST HESABI", *([f"IBAN: {iban}"] if iban else []), "Para Birimi: TL", "", basliklar]
    return ("\r\n".join([*ust, *satirlar]) + "\r\n").encode("utf-8-sig")


DEVIR = [
    "19.12.2026;Nakit Yatirma D8a;;48.296,00;48.296,00",
    "20.12.2026;D8a-1;7.244,40;;41.051,60",
    "21.12.2026;D8a-2;;15.092,50;56.144,10",
    "22.12.2026;D8a-3;1.815,63;;54.328,47",
]


HAREKET = [
    "19.12.2026;H-1;;48.296,00;148.296,00",
    "20.12.2026;H-2;7.244,40;;141.051,60",
    "21.12.2026;H-3;;15.092,50;156.144,10",
    "22.12.2026;H-4;1.815,63;;154.328,47",
]


async def _on(veri: bytes, db: Any = None, org: str | None = None) -> dict[str, Any]:
    d = (await onizle(db, Sahip(org, "u"), [("ekstre.csv", veri)]))["dosyalar"][0]
    return d["onizleme"]


@pytest.mark.anyio
async def test_bekleyen_satir_dosya_toplamina_girmez_ayri_satirda_durur() -> None:
    o = await _on(ekstre(DEVIR))
    assert o["sayilar"]["bekleyen"] == 1
    assert o["dosya_toplamlari"] == [{
        "para": "TRY", "hareket": 3, "giris_kurus": 1_509_250, "cikis_kurus": 906_003, "toplanamayan": 0,
        "bekleyen": {"hareket": 1, "giris_kurus": 4_829_600, "cikis_kurus": 0, "toplanamayan": 0},
    }]


@pytest.mark.asyncio
async def test_hesap_sorusu_bekleyen_satirlar_her_yerde_bekleyen_sayilir(client):
    _, org, uid = await _org(client, "onizleme-tek-kaynak@x.com")
    await _upload(client, org, uid, None, "ilk.csv")
    satirlar = [
        "01.12.2026;E4-1;;13.826,00;82.956,00",
        "01.12.2026;E4-2;3.456,50;;79.499,50",
        "01.12.2026;E4-4;;20.739,00;100.238,50",
    ]
    async with client._maker() as db:
        o = await _on(ekstre(satirlar, iban=IBAN.split(":")[1]), db, org)
    s = o["sayilar"]
    assert (s["okunan"], s["kabul"], s["bekleyen"], s["yeni"], s["hesap_sorusu"]) == (3, 0, 3, 0, 3)
    assert o["dosya_toplamlari"] == [{
        "para": "TRY", "hareket": 0, "giris_kurus": 0, "cikis_kurus": 0, "toplanamayan": 0,
        "bekleyen": {"hareket": 3, "giris_kurus": 3_456_500, "cikis_kurus": 345_650, "toplanamayan": 0},
    }]


@pytest.mark.anyio
async def test_bakiye_sutunu_tutuyorsa_acilis_hareket_kapanis_soylenir() -> None:
    b = (await _on(ekstre(HAREKET)))["bakiye_sutunu"]
    assert (b["durum"], b["para"], b["acilis"], b["hareket_toplami"], b["beklenen_kapanis"], b["kapanis"], b["fark"]) == (
        "tutuyor", "TRY", "100000.00", "54328.47", "154328.47", "154328.47", "0.00")


@pytest.mark.anyio
async def test_devir_sorusu_yanitsizken_acilis_ve_hareket_soylenmez() -> None:
    b = (await _on(ekstre(DEVIR)))["bakiye_sutunu"]
    assert (b["durum"], b["acilis"], b["hareket_toplami"], b["beklenen_kapanis"], b["kapanis"]) == (
        "tutuyor", None, None, None, "54328.47")
    assert b["bekleyen_dahil"]["adet"] == 1


def uzun(atlanan: int) -> list[str]:
    """15 günlük giriş, her biri 100,00; `atlanan` günü dosyadan çıkarılır (bakiyeler onu saymaya devam eder)."""
    return [f"{g:02d}.12.2026;U-{g};;100,00;{1000 + g * 100}" + ",00" for g in range(1, 16) if g != atlanan]


@pytest.mark.anyio
async def test_eksik_satirli_ekstrede_fark_ve_ilk_tutmayan_satir_soylenir_yukleme_engellenmez() -> None:
    o = await _on(ekstre(uzun(8)))
    b = o["bakiye_sutunu"]
    assert (b["durum"], b["fark"], b["kapanis"]) == ("tutmuyor", "100.00", "2500.00")
    assert b["satir"] == 12          # başlık 4. satır, hareketler 5'ten; çıkarılan 8. günün yerindeki satır 12.
    assert o["onaylanabilir"] is True


@pytest.mark.anyio
async def test_kisa_dosyada_da_fark_soylenir_ama_yon_toplama_girmez() -> None:
    """Üç satırlık dosyada okuyucu yönleri onaylamaz ve her satır bekler; kontrol dosyanın kendi sütununu karşılaştırır."""
    o = await _on(ekstre([HAREKET[0], HAREKET[1], HAREKET[3]]))
    b = o["bakiye_sutunu"]
    assert (b["durum"], b["fark"], b["satir"]) == ("tutmuyor", "15092.50", 7)
    assert [t["hareket"] for t in o["dosya_toplamlari"]] == [0]          # nothing is summed as accepted
    assert o["dosya_toplamlari"][0]["bekleyen"]["toplanamayan"] == 3


@pytest.mark.anyio
async def test_yeniden_eskiye_sirali_ekstre_de_tutar() -> None:
    b = (await _on(ekstre(HAREKET[::-1])))["bakiye_sutunu"]
    assert (b["durum"], b["acilis"], b["kapanis"]) == ("tutuyor", "100000.00", "154328.47")


@pytest.mark.anyio
async def test_bakiye_sutunu_yoksa_kontrol_edilemedi_denir_rakam_uydurulmaz() -> None:
    satirlar = [s.rsplit(";", 1)[0] for s in HAREKET]
    b = (await _on(ekstre(satirlar, "Tarih;Açıklama;Borç;Alacak")))["bakiye_sutunu"]
    assert b == {"durum": "kontrol_edilemedi", "neden": "bakiye_sutunu_yok"}


def _cumle(**ek: Any) -> str:
    return _generate_deterministic_sentences(
        net_change_cents=0, end_balance_cents=100_000, starting_cash_cents=100_000, approaching_title="GİB",
        approaching_amount_cents=1_993_603, approaching_date="2026-12-28", action_title="", action_detail="",
        action_amount_cents=0, **ek,
    )[1]


def test_pazartesi_cumlesi_tahmini_tutari_tahmini_diye_soyler() -> None:
    assert "tahmini" in _cumle(approaching_estimated=True)
    assert "tahmini" not in _cumle()
