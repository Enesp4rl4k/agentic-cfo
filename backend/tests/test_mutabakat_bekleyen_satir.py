"""Bakiye kontrolü yanıtlanmamış satır varken hüküm vermez: ne "tutuyor" ne "tutmuyor" (inceleme #326, S2).

Bir devir ya da toplam satırı hareket değildir; toplama katılırsa tutan ekstre "tutmuyor" görünür, katılmazsa da yanıtı
kullanıcı adına vermiş oluruz. Hüküm bütün satırlar kesinleşince söylenir.
"""
from __future__ import annotations

from typing import Any

import pytest

from app.services.ingest.mutabakat import ACILIS, KAPANIS, Beyan, kontrol
from tests.test_ekstre_onizleme_tutarlilik import (  # noqa: F401 - _ortam is an autouse fixture
    _on,
    _ortam,
)

GC = "Tarih;Açıklama;Giriş;Çıkış"
HAREKET = ["02.03.2026;KURGU A;12.500,00;", "05.03.2026;KURGU KİRA;;7.500,00", "13.03.2026;KURGU B;3.480,50;", "16.03.2026;KURGU C;;250,00",
           "20.03.2026;KURGU D;1.000,00;"]
TOPLAMLAR = ["31.03.2026;Aylık Gelen Özeti;16.980,50;", "31.03.2026;Aylık Giden Özeti;;7.750,00"]


def dosya(*satirlar: str, acilis: bool = True, kapanis: str = "109.230,50", baslik: str = GC) -> bytes:
    ust = ["KURGU HESAP", "Para Birimi: TL", *(["Açılış Bakiyesi: 100.000,00"] if acilis else []), "", baslik]
    return ("\r\n".join([*ust, *satirlar, f"Kapanış Bakiyesi: {kapanis}"]) + "\r\n").encode("utf-8-sig")


@pytest.mark.anyio
async def test_toplam_satirlari_beklerken_tutmuyor_denmez_kac_satir_beklendigi_soylenir() -> None:
    o = await _on(dosya(*HAREKET, *TOPLAMLAR))
    assert o["sayilar"]["bekleyen"] == 2
    (m,) = o["mutabakat"]
    assert (m["durum"], m["neden"], m["bekleyen_satir"], m["satirlar"]) == ("hesaplanamadi", "yanit_bekleyen_satir_var", 2, [11, 12])
    assert not {"fark", "hareket_toplami", "beklenen_kapanis"} & set(m)          # yarım bir fark da gösterilmez
    assert "mutabakat_tutmuyor" not in {u["kod"] for u in o["uyarilar"]}


@pytest.mark.anyio
async def test_devreden_bakiye_satiri_hem_acilis_hem_hareket_sayilmaz() -> None:
    o = await _on(dosya("01.03.2026;Devreden Bakiye;100.000,00;", *HAREKET, acilis=False))
    (m,) = o["mutabakat"]
    assert (m["durum"], m["neden"], m["bekleyen_satir"]) == ("hesaplanamadi", "yanit_bekleyen_satir_var", 1)


@pytest.mark.anyio
@pytest.mark.parametrize("kapanis,durum,fark", [("109.230,50", "tutuyor", "0.00"), ("109.230,51", "tutmuyor", "0.01")])
async def test_bekleyen_yoksa_hukum_verilir(kapanis: str, durum: str, fark: str) -> None:
    (m,) = (await _on(dosya(*HAREKET, kapanis=kapanis)))["mutabakat"]
    assert (m["durum"], m["fark"]) == (durum, fark)


@pytest.mark.anyio
async def test_bakiye_sutunundaki_kontrol_de_toplam_satiri_beklerken_hukum_vermez() -> None:
    bakiyeler = ["112.500,00", "105.000,00", "108.480,50", "108.230,50", "109.230,50"]
    b = [f"{h};{x}" for h, x in zip(HAREKET, bakiyeler, strict=True)] + ["31.03.2026;Aylık Gelen Özeti;16.980,50;;109.230,50"]
    o = await _on(("\r\n".join(["Para Birimi: TL", "", GC + ";Bakiye", *b]) + "\r\n").encode("utf-8-sig"))
    assert "summary_suspect" in {k for r in o["bekleyen"]["satirlar"] for k in r["nedenler"]}
    assert (o["bakiye_sutunu"]["durum"], o["bakiye_sutunu"].get("neden")) == ("kontrol_edilemedi", "yanit_bekleyen_satir_var")


def test_bekleyen_satir_disinda_kalan_nedenler_once_soylenir() -> None:
    """Açılışı yazmayan dosyada satırı yanıtlamak kontrolü mümkün kılmaz: asıl eksik söylenir."""
    satir: dict[str, Any] = {"amount_cents": 100, "type": "income", "currency": "TRY", "hold_reasons": ["summary_suspect"]}
    m = kontrol([Beyan(KAPANIS, 100, None, "Kapanış")], [satir])
    assert m is not None and m["neden"] == "acilis_ya_da_kapanis_bakiyesi_eksik_ya_da_birden_fazla"
    beyan = [Beyan(ACILIS, 0, None, "Açılış"), Beyan(KAPANIS, 100, None, "Kapanış")]
    m = kontrol(beyan, [satir])
    assert m is not None and (m["neden"], m["bekleyen_satir"], m["kalan_satir"]) == ("yanit_bekleyen_satir_var", 1, 1)
