"""Sütun düzeyi kararlar çoğunluktan alınır; hostile hücreler doğrusal sürede biter; olası mükerrer yalnız işaretlenir.

Kurallar (ve eşikleri) PR gövdesinde de yazılıdır; burada sınanır:
  tarih sırası   : kanıt veren hücrelerin >= %80'i ve >= 4 hücre aynı yönde -> karar o; uymayan hücre TEK BAŞINA bekler.
  ondalık ayracı : aynı kural.
  yön            : bakiye zinciri adımlarının >= %90'ı, ya da hepsi tek satırlık sapma ise >= %75 ve >= 3 adım.
"""
from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.api.veri_onizleme import onizle
from app.config import get_settings
from app.models.canonical_transaction import CanonicalTransaction
from app.parsers import lines
from app.parsers.balance_chain import holds
from app.parsers.direction import norm_header
from app.services.ingest import cells, para_beyani, sayfalar, table
from app.services.ingest.dosya_sinyalleri import (
    AY_ONCE,
    CELISKILI,
    GUN_ONCE,
    ondalik_ayraci,
    tarih_hucresi,
    tarih_sirasi,
    tutar_coz,
)
from app.services.ingest.ekle import Sahip
from app.services.ingest.olasi_mukerrer import dosya_icinde, kayitta
from tests.db_helpers import gecici_veritabani


@pytest.fixture(autouse=True)
def _ortam(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)

    async def taban_yok(_org: Any) -> str | None:
        return None

    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban_yok)


UST = "Hesap Para Birimi: TRY\r\n"


async def on(ad: str, veri: bytes, db: Any = None, org: str | None = None) -> dict[str, Any]:
    return (await onizle(db, Sahip(org, "u"), [(ad, veri)]))["dosyalar"][0]


# ── karar kuralları ─────────────────────────────────────────────────────────────────────────────────────────────

GUN = ["13/02/2026", "14/02/2026", "15/02/2026", "16/02/2026"]
AY = ["02/13/2026", "02/14/2026", "02/15/2026", "02/16/2026"]


@pytest.mark.parametrize(("hucreler", "beklenen"), [
    (GUN, GUN_ONCE), (AY, AY_ONCE),
    ([*GUN, "02/25/2026"], GUN_ONCE),                 # 4 / 5 = %80: tek bozuk hücre kararı bozmaz
    ([*GUN, "02/25/2026", "02/26/2026"], CELISKILI),  # 4 / 6 = %67: çoğunluk yok
    ([*GUN[:3], "02/25/2026"], CELISKILI),            # 3 hücre: en az 4 kanıt gerek
    ([*GUN[:3], *AY[:3]], CELISKILI),
    (["05/06/2026"], "belirsiz"),                      # hiç kanıt yok
])
def test_tarih_sirasi_cogunluktan_alinir(hucreler: list[str], beklenen: str) -> None:
    assert tarih_sirasi(hucreler) == beklenen


def test_cogunluga_uymayan_tarih_hucresi_okunmaz_digerleri_okunur() -> None:
    assert tarih_hucresi("15/02/2026", GUN_ONCE) == ("2026-02-15", None)
    assert tarih_hucresi("02/25/2026", GUN_ONCE) == (None, None)          # date_unreadable: kendi nedeniyle bekler


VIRGUL = ["1.234,56", "12,50", "3.000,00", "45,5"]


def test_ondalik_ayraci_cogunluktan_alinir_azinlik_hucre_bekler() -> None:
    assert ondalik_ayraci([*VIRGUL, "1,234.56"]) == ","
    assert ondalik_ayraci([*VIRGUL, "1,234.56", "9,876.54"]) == CELISKILI
    t = tutar_coz("1,234.56", ",")
    assert t.kurus is None and t.belirsiz                      # sessizce 1234,56 okunmaz
    assert tutar_coz("12.5", ",").belirsiz and tutar_coz("12,5", ",").kurus == 1250


@pytest.mark.parametrize(("e", "t", "izole", "beklenen"), [
    (9, 10, 0, True), (8, 10, 0, False), (4, 5, 1, True), (4, 5, 0, False), (2, 3, 1, False), (3, 4, 1, True),
    (3, 5, 2, False), (0, 0, 0, False),
])
def test_bakiye_zinciri_esigi(e: int, t: int, izole: int, beklenen: bool) -> None:
    assert holds(e, t, izole) is beklenen


async def test_tarih_sutunundaki_tek_ters_hucre_dosyayi_bekletmez_ve_sutun_karari_soylenir() -> None:
    satirlar = ["Tarih;Açıklama;Giriş;Çıkış"] + [f"{13 + i}/02/2026;Satış {i};{100 + i},00;" for i in range(7)]
    satirlar.insert(4, "02/25/2026;Ters hücre;50,00;")
    p = (await on("e.csv", (UST + "\r\n".join(satirlar) + "\r\n").encode("cp1254")))["onizleme"]
    assert (p["sayilar"]["kabul"], p["sayilar"]["bekleyen"]) == (7, 1)
    (b,) = p["bekleyen"]["satirlar"]
    assert b["nedenler"] == ["date_unreadable"] and b["satir"] == 6
    (k,) = [x for x in p["sutun_kararlari"] if x["karar"] == "tarih_sirasi"]
    assert (k["sutun"], k["durum"], k["sonuc"], k["azinlik"]) == ("Tarih", "cogunlukla", GUN_ONCE, 1)
    assert k["esik"] == {"oran": 0.8, "en_az": 4}
    assert k["satirlar"] == [b["satir"]]        # bekletilen hücrenin dosyadaki satırı, çıkarım değil


async def test_tarih_sutunu_celiskiliyse_hangi_sutun_neden_soylenir() -> None:
    satirlar = ["Tarih;Açıklama;Giriş;Çıkış", *[f"{13 + i}/02/2026;Gün {i};10,00;" for i in range(3)],
                *[f"02/{13 + i}/2026;Ay {i};10,00;" for i in range(3)], "05/06/2026;Belirsiz;10,00;"]
    p = (await on("e.csv", (UST + "\r\n".join(satirlar) + "\r\n").encode("cp1254")))["onizleme"]
    (k,) = [x for x in p["sutun_kararlari"] if x["karar"] == "tarih_sirasi"]
    assert (k["sutun"], k["durum"], k["sonuc"]) == ("Tarih", "celiskili", None) and k["kanit"][GUN_ONCE] == 3
    assert k["satirlar"] == []                  # çelişkili sütunda tek tek hücre seçilmez
    assert any(u["kod"] == "sutun_karari_celiskili" and u["params"]["sutun"] == "Tarih" for u in p["uyarilar"])
    assert any(s["kod"] == "date_ambiguous" for s in p["bekleyen"]["sorunlar"])


async def test_ondalik_azinlik_hucresinin_satiri_karara_yazilir() -> None:
    satirlar = ["Tarih;Açıklama;Giriş;Çıkış"] + [f"{13 + i}/02/2026;Satış {i};{100 + i},50;" for i in range(6)]
    satirlar.insert(3, "20/02/2026;Nokta ayraçlı;1,234.56;")
    p = (await on("e.csv", (UST + "\r\n".join(satirlar) + "\r\n").encode("cp1254")))["onizleme"]
    (k,) = [x for x in p["sutun_kararlari"] if x["karar"] == "ondalik_ayraci"]
    (b,) = [r for r in p["bekleyen"]["satirlar"] if "amount_uncertain" in r["nedenler"]]
    assert (k["durum"], k["sonuc"], k["azinlik"]) == ("cogunlukla", ",", 1)
    assert k["satirlar"] == [b["satir"]]


def _ekstre(aciklama: str, kodlama: str) -> bytes:
    return (UST + f"Tarih;Açıklama;Giriş;Çıkış\r\n13/02/2026;{aciklama};100,00;\r\n14/02/2026;Satış;50,00;\r\n").encode(kodlama)


@pytest.mark.parametrize(("veri", "sorunlu"), [
    (_ekstre("Çalışan maaşı ğüşıöç", "cp1254"), False),
    (_ekstre("Çalışan maaşı", "utf-8"), False),
    (_ekstre("Çal\ufffdşan", "utf-8"), True),                                   # dosyanın kendisinde okunamayan harf
    (_ekstre("Çalışan", "cp1254").replace("Satış".encode("cp1254"), b"Sat\x81"), True),         # 0x81 Windows-1254'te tanımsız: son çare ISO-8859-9
])
async def test_kodlama_sorunlu_yalniz_bilinen_belirtilerden(veri: bytes, sorunlu: bool) -> None:
    b = (await on("e.csv", veri))["onizleme"]["bicim"]
    assert b["kodlama_sorunlu"] is sorunlu


# ── hostile hücreler: doğrusal süre ─────────────────────────────────────────────────────────────────────────────

N = 50_000
HUCRELER = {
    "ac_parantez": "(" * N, "ac_koseli": "[" * N, "parantezli": "(" * (N // 2) + ")" * (N // 2), "bosluk": " " * N,
    "rakam_bosluk": "1" + " " * N + "x", "harf": "a" * N, "karisik": "([" * (N // 2),
}


@pytest.mark.parametrize("ad", sorted(HUCRELER))
def test_norm_header_ve_anahtar_hostile_hucrede_doguru_surede_biter(ad: str) -> None:
    for islev in (norm_header, table.anahtar):
        t0 = time.perf_counter()
        assert islev(HUCRELER[ad]) == ""            # 200 karakterden uzun hücre başlık değildir
        assert time.perf_counter() - t0 < 0.5


def test_norm_header_normal_basliklar_eskisi_gibi() -> None:
    assert norm_header("Borç Tutarı (TL)") == "borc tutari" and norm_header("B/A") == "b a"
    assert norm_header("Tutar [adet] (TL") == "tutar"           # kapanmayan "(" kalır, "tl" atılır
    assert table.anahtar("Brüt Maaş (TL)") == "brut maas"
    assert norm_header("(" * 150) == ""                                       # yalnız ayraç: sözcük yok


KALIPLAR = {
    "para_birimi_alani": (cells._PARA_BIRIMI_ALANI, "currency" + " " * N + "!"),
    "tutarli_para_rakam": (sayfalar._TUTARLI_PARA, "1" * N),
    "tutarli_para_bosluk": (sayfalar._TUTARLI_PARA, "1" * N + " " * N + "x"),
    "tutarli_para_nokta": (sayfalar._TUTARLI_PARA, "1." * (N // 2) + "x"),
    "para_sekli": (lines._MONEY_SHAPE, "1" * N), "para_isaretli": (lines._CURRENCY_MARKED, "1" * N + " " * 3),
    "etiketli_satir": (lines._LABELLED_LINE, "hesap" + " " * N + "x"),
}


@pytest.mark.parametrize("ad", sorted(KALIPLAR))
def test_hucreye_uygulanan_kalipler_dogrusal(ad: str) -> None:
    kalip, girdi = KALIPLAR[ad]
    t0 = time.perf_counter()
    kalip.search(girdi)
    assert time.perf_counter() - t0 < 0.5


def test_hostile_hucreler_okuyucuyu_cokertmez_ve_hizli_biter() -> None:
    t0 = time.perf_counter()
    assert para_beyani.baslik_beyani("Para Birimi" + " " * N + "!") is None
    assert para_beyani.baslik_beyani("currency: (" + " " * N + "TRY)") is None
    for hucre in ("9" * N, "1." * (N // 2), "-" * N, "1,5E+06" * 1000):
        t = tutar_coz(hucre)
        assert t.kurus is None or t.belirsiz or hucre == "-" * N
    assert tarih_hucresi("1/" * (N // 2), GUN_ONCE)[0] is None
    assert time.perf_counter() - t0 < 2


# ── olası mükerrer ─────────────────────────────────────────────────────────────────────────────────────────────

def _satir(gun: str, tutar: int, yon: str, ad: str, para: str = "TRY") -> dict[str, Any]:
    return {"transaction_date": gun, "amount_cents": tutar, "type": yon, "description": ad, "currency": para}


def test_dosya_icinde_olasi_mukerrer_ayni_gun_tutar_yon_farkli_aciklama() -> None:
    rows = [
        _satir("2026-02-03", 5000, "expense", "KIRA ODEMESI"), _satir("2026-02-03", 5000, "expense", "Kira Ödemesi - şubat"),
        _satir("2026-02-03", 5000, "income", "KIRA ODEMESI"),         # yön farklı: değil
        _satir("2026-02-04", 5000, "expense", "KIRA ODEMESI"),       # gün farklı: değil
        _satir("2026-02-05", 700, "expense", "AYNI"), _satir("2026-02-05", 700, "expense", "ayni."),   # aynı açıklama: birebir sorusu
        _satir("2026-02-06", 800, "expense", "A", "TRY"), _satir("2026-02-06", 800, "expense", "B", "USD"),   # para farklı: değil
    ]
    assert dosya_icinde(rows) == {0, 1}


async def test_onizleme_olasi_mukerrer_ayri_sayi_ve_satir_bayragi_hicbir_satir_atlanmaz() -> None:
    satirlar = ["Tarih;Açıklama;Giriş;Çıkış",
                "03.02.2026;KİRA ÖDEMESİ;;5.000,00", "03.02.2026;KİRA ŞUBAT EFT 123;;5.000,00",
                "04.02.2026;AYNI AÇIKLAMA;;70,00", "04.02.2026;AYNI AÇIKLAMA;;70,00",
                "05.02.2026;SATIŞ;900,00;"]
    p = (await on("e.csv", (UST + "\r\n".join(satirlar) + "\r\n").encode("cp1254")))["onizleme"]
    assert p["sayilar"]["kabul"] == 5 and p["sayilar"]["olasi_mukerrer"] == 2          # hiçbiri atlanmadı
    assert [r["olasi_mukerrer"] for r in p["ornek"]] == [True, True, False, False, False]
    assert {s["kaynak"] for s in p["olasi_mukerrer"]["satirlar"]} == {"dosya"}
    assert p["sayilar"]["tekrar"] is None                                              # birebir sayımı ayrı kalır
    assert any(u["kod"] == "olasi_mukerrer" and u["params"]["adet"] == 2 for u in p["uyarilar"])


async def test_kayitli_defterdeki_ayni_gun_tutar_yon_farkli_aciklama_olasi_mukerrerdir() -> None:
    org = str(uuid.uuid4())

    def kayit(kid: str, ad: str, gun: int = 3) -> CanonicalTransaction:
        return CanonicalTransaction(
            id=str(uuid.uuid4()), org_id=org, source_type="fingerprint", source_record_id=kid,
            transaction_date=datetime(2026, 2, gun, tzinfo=UTC), amount_cents=500000, currency="TRY", direction="expense",
            description=ad, category="rent", ledger_status="active", basis="cash")

    async with gecici_veritabani() as maker:
        async with maker() as db:
            db.add_all([kayit("fp:a#1", "KIRA ODEMESI"), kayit("fp:b#1", "BASKA ISLEM", 9)])
            await db.commit()
            rows = [
                _satir("2026-02-03", 500000, "expense", "KIRA ŞUBAT EFT 123"),   # farklı açıklama -> olası
                _satir("2026-02-03", 500000, "expense", "Kira Ödemesi"),         # aynı açıklama -> birebir, olası DEĞİL
                _satir("2026-02-03", 500000, "income", "KIRA"),                   # yön farklı
                _satir("2026-02-04", 500000, "expense", "KIRA"),                  # gün farklı
            ]
            assert await kayitta(db, org, rows) == {0}
            assert await kayitta(db, str(uuid.uuid4()), rows) == set()            # başka şirketin defteri görülmez
            assert await kayitta(None, org, rows) == set()
