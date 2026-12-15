"""MT940: ayrıştırıcı ve yüklemedeki yolu.

ÖNEMLİ: ayrıştırıcı, yayımlanmış SWIFT MT940 alan tanımlarına göre yazıldı; GERÇEK bir banka MT940 dosyasıyla
SINANMADI (böyle bir dosya yoktu). Aşağıdaki dosyalar kurgusaldır.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.config import get_settings
from app.parsers.mt940 import ayristir, mt940_mi
from app.services.ingest.ekle import Sahip
from app.services.ingest.mt940_tablo import mt940_oku
from app.api.veri_onizleme import onizle
from app.services.ingest.recognize import KESIN, tani

TEK = """:20:STMT0001
:25:TR330006100519786457841326
:28C:00012/001
:60F:C260201TRY1000,00
:61:2602010201C250,00NTRFNONREF//BANKREF1
:86:HAVALE GELEN
ÖZTÜRK İŞ ORTAKLIĞI
:61:260202D100,50NCHKCEK12
check detail
:86:020?00ODEME?20KIRA?21OCAK?32ALI VELI
:61:260203RC20,00NTRFIPTAL1
:86:IPTAL EDILEN TAHSILAT
:61:260204RD5,25NTRFIPTAL2
:86:IPTAL EDILEN ODEME
:62F:C260204TRY1129,50
-
"""
# 1000,00 + 250,00 - 100,50 - 20,00 + 5,25 = 1134,75 (RC para çıkışı, RD para girişi)
TEK_DOGRU = TEK.replace("1129,50", "1134,75")

IKI = """{1:F01BANKTRXXAXXX0000000000}{2:O9400000000000BANKTRXXAXXX00000000000000000000N}{4:
:20:A1
:25:TR330006100519786457841326
:28C:1/1
:60F:C260201TRY1000,00
:61:2602030203C500,00NTRFREF1
:86:TAHSILAT
:62F:C260203TRY1500,00
-}
{1:F01BANKTRXXAXXX0000000000}{4:
:20:B1
:25:TR330006100519786457841999
:28C:1/1
:60F:C260201USD200,00
:61:2602030203D50,00NTRFREF2
:86:USD ODEME
:62F:C260203USD150,00
-}
"""


def test_tek_ekstre_alanlari_okunur() -> None:
    (e,) = ayristir(TEK_DOGRU).ekstreler
    assert (e.referans, e.hesap, e.sira, e.para) == ("STMT0001", "TR330006100519786457841326", "00012/001", "TRY")
    assert e.acilis is not None and e.acilis.isaretli == Decimal("1000.00") and e.acilis.tarih == date(2026, 2, 1)
    assert e.kapanis is not None and e.kapanis.isaretli == Decimal("1134.75")
    assert [h.isaret for h in e.hareketler] == ["C", "D", "RC", "RD"]
    assert [h.isaretli for h in e.hareketler] == [Decimal("250.00"), Decimal("-100.5"), Decimal("-20.00"), Decimal("5.25")]


def test_coklu_satirli_86_birlesir_ve_ham_metin_saklanir() -> None:
    h = ayristir(TEK).ekstreler[0].hareketler[0]
    assert h.aciklama == "HAVALE GELEN ÖZTÜRK İŞ ORTAKLIĞI" and "\n" in h.ham_86
    assert (h.musteri_ref, h.banka_ref, h.tur_kodu, h.valor, h.giris_tarihi) == ("NONREF", "BANKREF1", "NTRF", date(2026, 2, 1), date(2026, 2, 1))


def test_yapilandirilmis_86_amac_ve_isim_alt_alanlarini_aciklama_yapar() -> None:
    h = ayristir(TEK).ekstreler[0].hareketler[1]
    assert h.aciklama == "KIRA OCAK ALI VELI" and h.alt_alanlar["20"] == "KIRA" and h.ek_detay == "check detail"


def test_iptal_isaretleri_yonu_swift_tanimina_gore_verir() -> None:
    rc, rd = ayristir(TEK).ekstreler[0].hareketler[2:]
    assert rc.para_cikisi is True and rd.para_cikisi is False


def test_mutabakat_tutar_ve_tutmaz() -> None:
    assert ayristir(TEK_DOGRU).ekstreler[0].mutabakat()["durum"] == "tutuyor"
    m = ayristir(TEK).ekstreler[0].mutabakat()
    assert m["durum"] == "tutmuyor" and m["fark"] == "-5.25"        # kapanış 1129,50, hareketlerden 1134,75


def test_iki_ekstre_swift_bloklariyla_ve_ayri_para_birimiyle() -> None:
    d = ayristir(IKI)
    assert [(e.referans, e.para, len(e.hareketler)) for e in d.ekstreler] == [("A1", "TRY", 1), ("B1", "USD", 1)]
    assert all(e.mutabakat()["durum"] == "tutuyor" for e in d.ekstreler)


def test_giris_tarihi_yilbasinda_deger_tarihinin_yilini_izler() -> None:
    t = ":20:X\n:60F:C261230TRY0,00\n:61:2612310102C1,00NTRFA\n:62F:C260102TRY1,00\n"
    h = ayristir(t).ekstreler[0].hareketler[0]
    assert h.valor == date(2026, 12, 31) and h.giris_tarihi == date(2027, 1, 2)


def test_tanimadigimiz_alan_saklanir_ve_uyari_verilir() -> None:
    d = ayristir(TEK_DOGRU.replace(":62F:", ":99X:BILINMEYEN ALAN\n:62F:"))
    assert any(u.kod == "bilinmeyen_alan" for u in d.uyarilar)
    assert d.ekstreler[0].hareketler[-1].ek_alanlar == [":99X:BILINMEYEN ALAN"]


def test_okunamayan_61_satiri_dusmez_okunamadi_diye_isaretlenir() -> None:
    d = ayristir(TEK_DOGRU.replace("260202D100,50NCHKCEK12", "BOZUK SATIR 123"))
    hs = d.ekstreler[0].hareketler
    assert len(hs) == 4 and hs[1].okunamadi and hs[1].isaretli is None
    assert d.ekstreler[0].mutabakat()["durum"] == "hesaplanamadi"


@pytest.mark.parametrize("metin", ["", "merhaba", ":20:", ":61:", ":60F:", "-", "{4:", ":61:\n:86:", "\x00\xff"])
def test_bos_ve_bozuk_metin_hata_vermez(metin: str) -> None:
    ayristir(metin)


def test_mt940_mi_yalniz_musteri_ekstresini_tanir() -> None:
    assert mt940_mi(TEK) and mt940_mi(IKI)
    assert not mt940_mi("Tarih;Açıklama;Tutar\n03.02.2026;X;10,00\n")


# ── Yüklemedeki yolu ────────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)


async def on(ad: str, veri: bytes) -> dict[str, Any]:
    return (await onizle(None, Sahip(None, "u"), [(ad, veri)]))["dosyalar"][0]


@pytest.mark.parametrize("ad", ["e.sta", "e.mt940", "e.940", "e.txt"])
async def test_mt940_dosyasi_uzantisi_ne_olursa_olsun_tanınır(ad: str) -> None:
    t = tani(TEK_DOGRU.encode("cp1254"), ad)
    assert t.durum == KESIN and "MT940" in (t.etiket or "")


async def test_mt940_onizlemesi_yon_para_birimi_ve_mutabakati_gosterir() -> None:
    p = (await on("e.sta", TEK_DOGRU.encode("cp1254")))["onizleme"]
    assert p["bicim"]["tur"] == "mt940" and p["bicim"]["kodlama"] == "cp1254" and p["bicim"]["ekstre_sayisi"] == 1
    assert p["sayilar"]["kabul"] == 4 and p["sayilar"]["bekleyen"] == 0
    assert [(r["yon"], r["tutar_kurus"]) for r in p["ornek"]] == [("income", 25000), ("expense", 10050), ("expense", 2000), ("income", 525)]
    assert p["para"]["kodlar"] == {"TRY": 4}
    (m,) = p["mutabakat"]
    assert m["durum"] == "tutuyor" and m["acilis"] == "1000.00" and m["kapanis"] == "1134.75"
    assert {"iki_haneli_yil", "iptal_hareketi"} <= {u["kod"] for u in p["uyarilar"]}


async def test_mt940_mutabakat_tutmuyorsa_fark_gosterilir() -> None:
    p = (await on("e.sta", TEK.encode("cp1254")))["onizleme"]
    (m,) = p["mutabakat"]
    assert m["durum"] == "tutmuyor" and m["fark"] == "-5.25" and p["sayilar"]["kabul"] == 4
    assert "mutabakat_tutmuyor" in {u["kod"] for u in p["uyarilar"]}


async def test_mt940_iki_ekstre_ayri_para_birimi_ve_ayri_mutabakat() -> None:
    p = (await on("e.sta", IKI.encode("ascii")))["onizleme"]
    assert p["para"]["kodlar"] == {"TRY": 1, "USD": 1} and p["para"]["durum"] == "karisik"
    assert [m["para"] for m in p["mutabakat"]] == ["TRY", "USD"] and all(m["durum"] == "tutuyor" for m in p["mutabakat"])


async def test_mt940_okunamayan_satir_bekler_ve_dosya_satir_numarasi_soylenir() -> None:
    metin = TEK_DOGRU.replace("260202D100,50NCHKCEK12", "BOZUK SATIR 123")
    p = (await on("e.sta", metin.encode("cp1254")))["onizleme"]
    assert p["sayilar"]["kabul"] == 3 and p["sayilar"]["bekleyen"] == 1
    (satir,) = p["bekleyen"]["satirlar"]
    assert satir["satir"] == 8 and "amount_unreadable" in satir["nedenler"]     # :61: satırı dosyanın 8. satırı (5. satırdaki :86: iki satırlı)
    assert p["sayilar"]["hesaplanamayan"] == 0


async def test_mt940_para_birimi_dosyanin_kendisinden_gelir_tabana_dayanmaz() -> None:
    p = (await on("e.sta", IKI.encode("ascii")))["onizleme"]
    assert p["para"]["belirtilmemis_satir"] == 0 and p["para"]["varsayilan_uygulanan"] == 0


async def test_mt940_tablosu_ayni_boru_hattina_girer_ham_metin_korunur() -> None:
    okuma = mt940_oku(TEK_DOGRU.encode("cp1254"))
    assert okuma is not None
    ham = okuma.tablo.satirlar[0][-1]
    assert ":61:2602010201C250,00NTRFNONREF//BANKREF1" in str(ham) and ":86:HAVALE GELEN" in str(ham)
