"""Ekstre okuma sağlamlaştırması: sütun adı eşanlamlıları, tarih yazımları, önizlemedeki dosya toplamları.

Dosyalar üretilmiştir (sahte firma, tutar ve tarih); hiçbir bankanın gerçek biçimi bilinmiyor, bu yüzden bankaya özel bir şey
sınanmaz: yalnız genel adlar. Redis, ağ ve çalışma sırasına bağımlılık yok.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.api.veri_onizleme import onizle
from app.config import get_settings
from app.services.ingest.dosya_sinyalleri import tarih_hucresi
from app.services.ingest.dosya_toplami import dosya_toplamlari
from app.services.ingest.ekle import Sahip
from app.services.ingest.recognize import tani
from app.services.ingest.table import tarih


@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)
    monkeypatch.setattr("app.services.ingest.table.business_today", lambda: date(2026, 12, 20))


def csv(basliklar: list[str], satirlar: list[list[str]], ust: str = "Hesap Para Birimi: TRY\r\n") -> bytes:
    metin = ust + ";".join(basliklar) + "\r\n" + "".join(";".join(s) + "\r\n" for s in satirlar)
    return metin.encode("utf-8-sig")


GUNLER = ["01.12.2026", "02.12.2026", "03.12.2026", "04.12.2026", "05.12.2026"]


def hareketler(tarihler: list[str]) -> list[list[str]]:
    """Giren/Çıkan sütunlu üretilmiş hareketler: yön sorusu çıkmaz."""
    return [[t, f"URETILMIS FIRMA {i}", "" if i % 2 else f"{(i + 1) * 100},00", f"{(i + 1) * 100},00" if i % 2 else ""]
            for i, t in enumerate(tarihler)]


async def on(veri: bytes) -> dict[str, Any]:
    return (await onizle(None, Sahip(None, "u"), [("ekstre.csv", veri)]))["dosyalar"][0]


# ── sütun adları ───────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("basliklar", [
    ["Hareket Tarihi", "İşlem Açıklaması", "Giren Tutar", "Çıkan Tutar"],
    ["HAREKET TARİHİ", "AÇIKLAMA/DETAY", "GİREN TUTAR", "ÇIKAN TUTAR"],
    ["  İşlem Tarihi ", "Açıklama / Detay", "Giren Tutarı (TL)", "Çıkan Tutarı (TL)"],
    ["islem tarihi", "islem aciklamasi", "gelen tutar", "giden tutar"],
    ["Tarih", "Hareket Bilgisi", "Alacak Miktarı", "Borç Miktarı"],
])
def test_yaygin_sutun_adlari_taninir(basliklar: list[str]) -> None:
    veri = csv(basliklar, [[t, f"URETILMIS FIRMA {i}", "" if i % 2 else "100,00", "100,00" if i % 2 else ""] for i, t in enumerate(GUNLER)])
    t = tani(veri, "ekstre.csv")
    assert t.durum == "kesin" and t.tur == "bank_statement", t.ozet


@pytest.mark.parametrize(("tutar", "bakiye"), [("İşlem Tutarı", "Kalan Bakiye"), ("Tutar (TL)", "Bakiye (TL)"), ("Tutarı", "Güncel Bakiye")])
@pytest.mark.anyio
async def test_tutar_ve_bakiye_adlari_okunur(tutar: str, bakiye: str) -> None:
    satirlar = [[t, f"URETILMIS FIRMA {i}", f"-{(i + 1) * 10},00", f"{5000 - sum(range(1, i + 2)) * 10},00"] for i, t in enumerate(GUNLER)]
    d = await on(csv(["İşlem Tarihi", "Açıklama", tutar, bakiye], satirlar))
    alanlar = {e["alan"]: e["sutun"] for e in d["onizleme"]["eslesme"]["eslesen"]}
    assert alanlar["tutar"] == tutar and alanlar["bakiye"] == bakiye


@pytest.mark.anyio
async def test_hareket_tarihi_okunur_ve_onizleme_tarihleri_dogru() -> None:
    d = await on(csv(["Hareket Tarihi", "İşlem Açıklaması", "Giren Tutar", "Çıkan Tutar"], hareketler(GUNLER)))
    o = d["onizleme"]
    assert o["tarih_araligi"] == {"ilk": "2026-12-01", "son": "2026-12-05"}
    assert o["sayilar"]["kabul"] == 5 and not o["bekleyen"]["sorunlar"]


@pytest.mark.anyio
async def test_valor_hareket_tarihinin_yerine_gecmez() -> None:
    """Valör ayrı bir tarihtir: hareket tarihi de varsa tarih odur, valör hangi sırada olursa olsun."""
    satirlar = [["09.12.2026", t, f"URETILMIS FIRMA {i}", "" if i % 2 else "100,00", "100,00" if i % 2 else ""] for i, t in enumerate(GUNLER)]
    d = await on(csv(["Valör", "Hareket Tarihi", "Açıklama", "Giren Tutar", "Çıkan Tutar"], satirlar))
    assert d["onizleme"]["tarih_araligi"] == {"ilk": "2026-12-01", "son": "2026-12-05"}
    alan = {e["alan"]: e["sutun"] for e in d["onizleme"]["eslesme"]["eslesen"]}
    assert alan["tarih"] == "Hareket Tarihi"


@pytest.mark.anyio
async def test_eski_ad_hareket_tarihinden_once_gelir_ve_o_sessizce_secilmez() -> None:
    """"İşlem Tarihi" bugün de tarihtir; "Hareket Tarihi" onunla birlikte gelirse o sütun okunmaz, ayrı sütun olarak kalır."""
    satirlar = [[t, "02.01.2027", f"URETILMIS FIRMA {i}", "" if i % 2 else "100,00", "100,00" if i % 2 else ""] for i, t in enumerate(GUNLER)]
    d = await on(csv(["İşlem Tarihi", "Hareket Tarihi", "Açıklama", "Giren Tutar", "Çıkan Tutar"], satirlar))
    o = d["onizleme"]
    assert {e["alan"]: e["sutun"] for e in o["eslesme"]["eslesen"]}["tarih"] == "İşlem Tarihi"
    assert "Hareket Tarihi" in o["eslesme"]["tutulan"]
    assert o["tarih_araligi"] == {"ilk": "2026-12-01", "son": "2026-12-05"}


def test_iki_belirsiz_ad_arasinda_secilmez_ve_dosya_tanimadi_olarak_kalir() -> None:
    veri = csv(["Hareket Tarihi", "Hareket Tarih", "Açıklama", "Giren Tutar", "Çıkan Tutar"],
               [[t, t, f"URETILMIS FIRMA {i}", "" if i % 2 else "100,00", "100,00" if i % 2 else ""] for i, t in enumerate(GUNLER)])
    t = tani(veri, "ekstre.csv")
    assert t.tur != "bank_statement" or t.durum != "kesin"


def test_iki_belirsiz_aciklama_arasinda_secilmez() -> None:
    veri = csv(["Tarih", "İşlem Adı", "Hareket Bilgisi", "Giren Tutar", "Çıkan Tutar"],
               [[t, "EFT", f"URETILMIS FIRMA {i}", "" if i % 2 else "100,00", "100,00" if i % 2 else ""] for i, t in enumerate(GUNLER)])
    t = tani(veri, "ekstre.csv")
    assert t.tur != "bank_statement" or t.durum != "kesin"


def test_guclu_aciklama_varsa_belirsiz_ad_onun_yerine_gecmez() -> None:
    veri = csv(["Tarih", "İşlem Adı", "Açıklama", "Giren Tutar", "Çıkan Tutar"],
               [[t, "EFT", f"URETILMIS FIRMA {i}", "" if i % 2 else "100,00", "100,00" if i % 2 else ""] for i, t in enumerate(GUNLER)])
    t = tani(veri, "ekstre.csv")
    assert t.durum == "kesin"
    assert next(a for a in t.adaylar if a.tur == "bank_statement").eslesen["açıklama"] == "Açıklama"


# ── tarih yazımı ───────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(("yazim", "beklenen"), [
    ("02.12.26", "2026-12-02"),
    ("2 Aralık 2026", "2026-12-02"),
    ("02 Ara 2026", "2026-12-02"),
    ("02 ARALIK 2026", "2026-12-02"),
    ("15 Şubat 2026", "2026-02-15"),
    ("3 Ağustos 2026 14:05", "2026-08-03T14:05:00"),
    ("2 Ara 26", "2026-12-02"),
    ("02-Dec-2026", "2026-12-02"),
])
def test_okunan_tarih_yazimlari(yazim: str, beklenen: str) -> None:
    assert tarih_hucresi(yazim, "belirsiz") == (beklenen, None)


@pytest.mark.parametrize("yazim", ["31 Şubat 2026", "32 Ara 2026", "2 Xyz 2026", "2 Ara 99", "02.12.99", "31/12/99", "2 Ara", "Aralık 2026"])
def test_okunmayan_tarih_yazimi_uydurulmaz(yazim: str) -> None:
    assert tarih_hucresi(yazim, "gun_once") == (None, None)


def test_noktali_tarih_kesin_egik_cizgili_belirsiz_kalir() -> None:
    assert tarih_hucresi("05.06.2026", "belirsiz") == ("2026-06-05", None)
    assert tarih_hucresi("05.06.26", "belirsiz") == ("2026-06-05", None)
    assert tarih_hucresi("05/06/2026", "belirsiz") == (None, "05/06/2026")        # kanıt yok: bekler (değişmedi)
    assert tarih_hucresi("05/06/26", "belirsiz") == (None, "05/06/26")            # iki haneli yıl da aynı kuralla bekler
    assert tarih_hucresi("05/06/26", "gun_once") == ("2026-06-05", None)
    assert tarih_hucresi("05/06/26", "ay_once") == ("2026-05-06", None)


def test_yuzyil_bugune_gore_ve_yalniz_sonraki_yila_kadar() -> None:
    assert tarih("2 Ara 27") == "2027-12-02"      # gelecek yıl: okunur (ekstre ileri tarihli olabilir)
    assert tarih("2 Ara 28") is None


def test_hostile_uzun_metin_hizli_biter() -> None:
    assert tarih("1 " + "a" * 5000 + " 2026") is None
    assert tarih_hucresi("1 " + "-" * 50000 + " 2026", "belirsiz") == (None, None)


@pytest.mark.anyio
async def test_ay_adli_ve_iki_haneli_yilli_dosya_okunur() -> None:
    tarihler = ["1 Aralık 2026", "02 Ara 2026", "3 Aralık 2026", "04 Ara 2026", "5 Aralık 2026"]
    d = await on(csv(["Tarih", "Açıklama", "Giren Tutar", "Çıkan Tutar"], hareketler(tarihler)))
    o = d["onizleme"]
    assert o["tarih_araligi"] == {"ilk": "2026-12-01", "son": "2026-12-05"} and o["sayilar"]["kabul"] == 5
    d = await on(csv(["Tarih", "Açıklama", "Giren Tutar", "Çıkan Tutar"], hareketler([f"0{i}.12.26" for i in range(1, 6)])))
    assert d["onizleme"]["tarih_araligi"] == {"ilk": "2026-12-01", "son": "2026-12-05"} and d["onizleme"]["sayilar"]["kabul"] == 5


@pytest.mark.anyio
async def test_egik_cizgili_belirsiz_tarih_bugunku_gibi_bekler() -> None:
    d = await on(csv(["Tarih", "Açıklama", "Giren Tutar", "Çıkan Tutar"], hareketler(["01/02/2026", "03/02/2026", "04/02/2026", "05/02/2026"])))
    assert {s["kod"] for s in d["onizleme"]["bekleyen"]["sorunlar"]} == {"date_ambiguous"} and d["onizleme"]["sayilar"]["kabul"] == 0


# ── önizlemedeki dosya toplamları ──────────────────────────────────────────────────────────────────────────────

def test_dosya_toplamlari_para_birimi_basina_ve_birlestirilmez() -> None:
    satirlar = [
        {"currency": "TRY", "type": "income", "amount_cents": 1000},
        {"currency": "TRY", "type": "expense", "amount_cents": 250},
        {"currency": "USD", "type": "income", "amount_cents": 500},
        {"currency": None, "type": "expense", "amount_cents": 70},
        {"currency": "TRY", "currency_assumed": True, "type": "income", "amount_cents": 9},    # dosya para birimi yazmıyor
        {"currency": "TRY", "type": None, "amount_cents": 5},                                  # yön belirsiz: toplanmaz
        {"currency": "USD", "type": "expense", "amount_cents": None},                          # tutar okunamadı: sıfır değil
    ]
    assert dosya_toplamlari(satirlar) == [
        {"para": "TRY", "hareket": 3, "giris_kurus": 1000, "cikis_kurus": 250, "toplanamayan": 1},
        {"para": "USD", "hareket": 2, "giris_kurus": 500, "cikis_kurus": 0, "toplanamayan": 1},
        {"para": None, "hareket": 2, "giris_kurus": 9, "cikis_kurus": 70, "toplanamayan": 0},
    ]


def test_dosya_toplamlari_bos_ve_tek_para_birimsiz() -> None:
    assert dosya_toplamlari([]) == []
    assert dosya_toplamlari([{"currency": "", "type": "income", "amount_cents": 1}]) == [
        {"para": None, "hareket": 1, "giris_kurus": 1, "cikis_kurus": 0, "toplanamayan": 0}]


@pytest.mark.anyio
async def test_onizleme_acilis_kapanis_etiketi_olmasa_da_toplam_verir() -> None:
    satirlar = [["01.12.2026", "URETILMIS A", "", "100,00"], ["02.12.2026", "URETILMIS B", "40,50", ""], ["03.12.2026", "URETILMIS C", "", "250,00"],
                ["04.12.2026", "URETILMIS D", "10,00", ""]]
    d = await on(csv(["Tarih", "Açıklama", "Çıkan Tutar", "Giren Tutar"], satirlar))
    o = d["onizleme"]
    assert o["mutabakat"] == []                                   # etiketli açılış/kapanış yok: kapanış iddiası da yok
    assert o["dosya_toplamlari"] == [{"para": "TRY", "hareket": 4, "giris_kurus": 35000, "cikis_kurus": 5050, "toplanamayan": 0}]
    assert not any("kapanis" in k for k in o["dosya_toplamlari"][0])
