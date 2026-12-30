"""Tek bozuk satır, iyi satırları bozmaz: "N iyi satır arasında K türünde TEK bozuk satır -> N iyi satır, temiz dosyadakiyle AYNI".

Gerçek bir tarayıcı koşusunda (altı hareketli, ;-ayrımlı cp1254 CSV) bir satırın okunamayan tarihi yüzünden altı satırın
HEPSİ "yön belirsiz" geldi ve açılış/kapanış mutabakatı "hesaplanamadı" oldu. Kök neden tarih değildi: o satırın bakiye
hücresi zincire uymuyordu; bir satırın yanlış bakiyesi komşu İKİ adımı birden bozar ve eski kural "adımların %90'ı tutmalı"
olduğundan 5 adımın 2'si (%60) bütün dosyayı bekletiyordu (`balance_chain.holds`).

İlkeler: tek bozuk satır yalnız kendi nedeniyle (ve satır numarasıyla) bekler; iyi satırlar yönünü ve tutarını korur;
mutabakat, yönü ya da tutarı belli olmayan satır varsa "hesaplanamadı" der ve HANGİ satırları söyler (yalnız okunanlarla
hesaplanmış, sessizce eksik bir fark gösterilmez).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.api.veri_onizleme import onizle
from app.config import get_settings
from app.parsers.mt940 import ayristir
from app.services.ingest.ekle import Sahip
from tests import banka_dosya_ornek as O
from tests.ekstre_tek_bozuk_ornek import BASLIK, HAREKETLER, TURLER, dosya_satirlari

FIX = Path(__file__).resolve().parent / "fixtures" / "ekstre_tek_bozuk"
BOZUK_SATIR = 10          # bozuk satırın dosyadaki 1 tabanlı satır numarası (başlık 7. satırda, 2 iyi hareketten sonra)
# bozuk satırın kendisi bekler (satır numarasıyla) ve mutabakat onu açıkça söyler; boş satır ve toplam satırı bekletmez
BEKLEYEN_TURLER = ("tarih", "tutar", "kayik", "altbilgi_not")


@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)


async def on(ad: str, veri: bytes) -> dict[str, Any]:
    out = await onizle(None, Sahip(None, "u"), [(ad, veri)])
    return out["dosyalar"][0]


def iyi_satirlar(p: dict[str, Any]) -> list[tuple[Any, ...]]:
    return sorted((r["tarih"], r["tutar_kurus"], r["yon"], r["aciklama"]) for r in p["ornek"])


def _veri(bicim: str, duzen: str, tur: str | None) -> tuple[str, bytes]:
    if bicim == "xls":
        return "e.xls", (FIX / f"{tur or 'temiz'}.xls").read_bytes()
    rows = dosya_satirlari(duzen, tur)
    return (f"e.{bicim}", O.csv_bytes(rows, "cp1254", ";") if bicim == "csv" else O.xlsx(rows))


_TEMIZ: dict[tuple[str, str], dict[str, Any]] = {}


async def temiz_dosya(bicim: str, duzen: str) -> dict[str, Any]:
    if (bicim, duzen) not in _TEMIZ:
        _TEMIZ[(bicim, duzen)] = (await on(*_veri(bicim, duzen, None)))["onizleme"]
    return _TEMIZ[(bicim, duzen)]


KOMBINASYONLAR = [("csv", d) for d in sorted(BASLIK)] + [("xlsx", "borc_alacak"), ("xls", "borc_alacak")]


@pytest.mark.parametrize("tur", TURLER)
@pytest.mark.parametrize(("bicim", "duzen"), KOMBINASYONLAR)
async def test_tek_bozuk_satir_iyi_satirlari_degistirmez(bicim: str, duzen: str, tur: str) -> None:
    temiz = await temiz_dosya(bicim, duzen)
    assert temiz["sayilar"]["kabul"] == len(HAREKETLER) and temiz["sayilar"]["bekleyen"] == 0
    d = await on(*_veri(bicim, duzen, tur))
    assert d["durum"] == "onizleme", d.get("mesaj")
    p = d["onizleme"]
    # N iyi satır, temiz dosyadakiyle birebir aynı tarih, tutar, yön, açıklama
    assert p["sayilar"]["kabul"] == len(HAREKETLER) and iyi_satirlar(p) == iyi_satirlar(temiz)
    assert p["sayilar"]["hesaplanamayan"] == 0
    (m,) = p["mutabakat"]
    if tur in BEKLEYEN_TURLER:
        assert p["sayilar"]["bekleyen"] == 1
        assert [r["satir"] for r in p["bekleyen"]["satirlar"]] == [BOZUK_SATIR]        # tek bozuk satır, kendi numarasıyla
        assert (m["durum"], m["neden"], m["belirsiz_satir"], m["satirlar"]) == (
            "hesaplanamadi", "yonu_ya_da_tutari_belirsiz_satir_var", 1, [BOZUK_SATIR])
    else:
        assert p["sayilar"]["bekleyen"] == 0 and p["bekleyen"]["sorunlar"] == []
        assert m["durum"] == "tutuyor" and m["fark"] == "0.00"


async def test_gercek_tarayici_kosusundaki_dosya_tek_bozuk_tarih() -> None:
    """Kanıt dosyası: Borç/Alacak, cp1254, ;, 5 iyi satır + tarihi '31.02.2026' olan bakiyesi zincire uymayan 1 satır."""
    metin = (
        "Hesap Sahibi: ÖRNEK TİCARET LTD. ŞTİ.\nIBAN: TR33 0006 1005 1978 6457 8413 26\nHesap Para Birimi: TRY\n"
        "Dönem: 01.02.2026 - 28.02.2026\nAçılış Bakiyesi: 10.000,00\n\n"
        "İşlem Tarihi;Açıklama;Borç;Alacak;Bakiye\n"
        "03.02.2026;HAVALE GELEN ÖZTÜRK İŞ ORTAKLIĞI;;12.500,00;22.500,00\n"
        "04.02.2026;KİRA ÖDEMESİ ŞUBAT;7.500,00;;15.000,00\n"
        "31.02.2026;TARİHİ BOZUK SATIR;;10,00;10.000,00\n"
        "05.02.2026;POS TAHSİLATI;;3.480,50;18.480,50\n"
        "06.02.2026;FATURA ÖDEMESİ;1.234,56;;17.245,94\n"
        "09.02.2026;EFT GİDEN;250,00;;16.995,94\nTOPLAM\nKapanış Bakiyesi: 16.995,94\n"
    )
    p = (await on("e.csv", metin.encode("cp1254")))["onizleme"]
    assert (p["sayilar"]["kabul"], p["sayilar"]["bekleyen"]) == (5, 1)
    assert sorted((r["tutar_kurus"], r["yon"]) for r in p["ornek"]) == sorted([
        (1250000, "income"), (750000, "expense"), (348050, "income"), (123456, "expense"), (25000, "expense")])
    (bozuk,) = p["bekleyen"]["satirlar"]
    assert bozuk["satir"] == 10 and "date_unreadable" in bozuk["nedenler"]
    (m,) = p["mutabakat"]
    assert (m["durum"], m["satirlar"], m["belirsiz_satir"]) == ("hesaplanamadi", [10], 1)


async def test_tarihi_okunamayan_ama_zincire_uyan_satir_yalniz_tarih_nedeniyle_bekler_ve_hukmu_erteler() -> None:
    """Gerçek bir işlem, tarihi yanlış yazılmış: bakiye zinciri tutar, satır TEK nedenle bekler. Yanıtlanana kadar
    "tutuyor" da "tutmuyor" da denmez; kaç satırın, hangisinin beklendiği söylenir (inceleme #326, S2)."""
    rows = dosya_satirlari("borc_alacak")
    ilk = next(i for i, r in enumerate(rows) if r and r[0] == "04.02.2026")
    rows[ilk][0] = "31.02.2026"
    p = (await on("e.csv", O.csv_bytes(rows, "cp1254", ";")))["onizleme"]
    assert (p["sayilar"]["kabul"], p["sayilar"]["bekleyen"]) == (len(HAREKETLER) - 1, 1)
    assert [r["nedenler"] for r in p["bekleyen"]["satirlar"]] == [["date_unreadable"]]
    (m,) = p["mutabakat"]
    assert (m["durum"], m["neden"], m["bekleyen_satir"], m["satirlar"]) == ("hesaplanamadi", "yanit_bekleyen_satir_var", 1, [ilk + 1])


# ── MT940: bir :61: satırı bozuksa ekstre kaybolmaz ──────────────────────────────────────────────────────────────

MT = (":20:STMT1\n:25:TR330006100519786457841326\n:28C:1/1\n:60F:C260201TRY1000,00\n"
      ":61:2602010201C250,00NTRFREF1\n:86:HAVALE GELEN\n"
      ":61:260202D100,50NCHKCEK12\n:86:CEK\n"
      ":61:260203D20,00NTRFREF3\n:86:KOMISYON\n"
      ":61:260204C5,25NTRFREF4\n:86:IADE\n"
      ":62F:C260204TRY1134,75\n-\n")
BOZUK_61 = {
    "metin": "BOZUK SATIR 123",
    "tutar_harf": "260202D1O0,50NCHKCEK12",
    "gecersiz_valor_tarihi": "261302D100,50NCHKCEK12",
    "isaret_yok": "260202100,50NCHKCEK12",
    "kesik": "260202D",
}


@pytest.mark.parametrize("tur", sorted(BOZUK_61))
async def test_mt940_tek_bozuk_61_satiri_ekstreyi_kaybettirmez(tur: str) -> None:
    temiz = (await on("e.sta", MT.encode("cp1254")))["onizleme"]
    d = await on("e.sta", MT.replace("260202D100,50NCHKCEK12", BOZUK_61[tur]).encode("cp1254"))
    assert d["durum"] == "onizleme", d.get("mesaj")
    p = d["onizleme"]
    iyi = [r for r in temiz["ornek"] if r["aciklama"] != "CEK"]
    assert p["sayilar"]["kabul"] == 3 and p["sayilar"]["bekleyen"] == 1 and p["sayilar"]["hesaplanamayan"] == 0
    assert sorted(map(str, p["ornek"])) == sorted(map(str, iyi))                # kalan üç hareket aynen
    (m,) = p["mutabakat"]
    if tur == "gecersiz_valor_tarihi":
        # tutarı ve yönü belli, yalnız tarihi okunamıyor: satır kendi nedeniyle bekler, bakiye hesabına girer ve tutar
        assert m["durum"] == "tutuyor"
        assert "date_unreadable" in p["bekleyen"]["satirlar"][0]["nedenler"]
    else:
        assert m["durum"] == "hesaplanamadi" and m["neden"] == "okunamayan_hareket"
        assert m["okunamayan"] == 1 and len(m["satirlar"]) == 1                     # hangi satır: dosyanın satır numarası
    (e,) = ayristir(MT.replace("260202D100,50NCHKCEK12", BOZUK_61[tur])).ekstreler
    assert len(e.hareketler) == 4 and sum(h.okunamadi for h in e.hareketler) == 1
    if tur != "gecersiz_valor_tarihi":
        assert [h.satir for h in e.hareketler if h.okunamadi] == m["satirlar"]
