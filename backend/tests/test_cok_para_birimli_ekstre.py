"""Çok hesaplı / çok para birimli ekstre: bakiye zinciri (hesap, para birimi) BAŞINA kurulur.

Sınama ölçüsü gerçektir (`tests/fixtures/ekstre_sekil_sinamasi/uret.py` her dosyanın doğru toplamını hareket listesinden hesaplar):
  * hesap hesap alt alta (para birimi sütunu, blok başlığı, "Devir Bakiye" satırlı) ve satırlar iç içe (para birimi sütunu, iki hesap + IBAN
    sütunu): her satır doğru yönle okunur, para birimi başına toplam gerçeğe eşit, hiçbir satır beklemez;
  * dosya hangi satırın hangi hesaba ait olduğunu HİÇ söylemiyorsa (iç içe, sütun ve başlık yok) tek zincir olarak okunur: dosya TEK soruyla
    bekler, hiçbir satır kabul edilmez, bakiye bir doğrulama olarak yalnız soru doğurur;
  * aynı tablonun CSV, XLSX ve konumlu PDF'i AYNI sonucu verir;
  * metin yoluyla okunan PDF'te "Devir Bakiye" satırı CSV'deki gibi hareket sayılmaz (soruya dönmez).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from app.services.held_rows import REASON_TEXT
from app.services.ingest.dosya_toplami import dosya_toplamlari
from tests.ekstre_yol import dogrudan, imza

URET = Path(__file__).resolve().parent / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"

OKUNUR = [
    "12_cok_para_birimli_hesap_hesap", "12b_cok_para_birimli_ic_ice", "12c_cok_para_birimli_blok_basliklari",
    "12e_iki_hesap_ayni_para_iban_sutunlu", "12f_cok_para_birimli_devirli_isaretsiz_tutar",
]
AYIRT_EDILEMEZ = "12d_cok_para_birimli_ic_ice_ayirt_edilemez"
TEMEL = [*OKUNUR, AYIRT_EDILEMEZ]


def _uret():
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret_cok", URET)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def korpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    hedef = tmp_path_factory.mktemp("cok_para")
    return hedef, _uret().uret(hedef)


async def _oku(yol: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    return await dogrudan(yol, "TRY", tmp_path, monkeypatch)


def _anahtar(r: dict[str, Any]) -> tuple[str, int, str, str]:
    return (str(r["transaction_date"])[:10], abs(int(r["amount_cents"])), str(r["type"]), str(r["currency"]))


@pytest.mark.parametrize("ad", OKUNUR)
async def test_her_hesap_kendi_zincirinde_okunur_toplamlar_gercege_esit_hicbir_satir_beklemez(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    t = truth[f"{ad}.csv"]
    _, kabul, bekleyen = await _oku(hedef / f"{ad}.csv", tmp_path, monkeypatch)
    assert bekleyen == [], f"{ad}: bekleyen satırlar: {[r.get('hold_reasons') for r in bekleyen]}"
    from collections import Counter

    assert Counter(_anahtar(r) for r in kabul) == Counter((d, a, y, p) for d, a, y, p in t["satirlar"])   # her hareket, doğru yön ve para birimiyle
    toplamlar = {r["para"]: r for r in dosya_toplamlari(kabul)}
    assert set(toplamlar) == set(t["para"])
    for para, gercek in t["para"].items():
        assert (toplamlar[para]["giris_kurus"], toplamlar[para]["cikis_kurus"]) == (gercek["giris"], gercek["cikis"]), f"{ad} {para}"
        assert toplamlar[para]["hareket"] == gercek["satir"]


async def test_ayirt_edilemeyen_ic_ice_dosya_tek_zincir_okunur_ve_tek_soruyla_bekler(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    t = truth[f"{AYIRT_EDILEMEZ}.csv"]
    _, kabul, bekleyen = await _oku(hedef / f"{AYIRT_EDILEMEZ}.csv", tmp_path, monkeypatch)
    assert kabul == []                                          # hiçbir rakam oluşmadı
    assert len(bekleyen) == t["satir"]
    assert len([r for r in bekleyen if r.get("direction_question")]) == 1
    assert {(r.get("direction_file") or {}).get("reason") for r in bekleyen} == {"balance_inconclusive"}


@pytest.mark.parametrize("ad", TEMEL)
async def test_csv_xlsx_ve_konumlu_pdf_ayni_sonucu_verir(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, _t = korpus
    sonuc = {}
    for uzanti, adi in (("csv", ad), ("xlsx", f"{ad}_xlsx"), ("pdf", f"{ad}_pdf")):
        klasor = tmp_path / uzanti
        klasor.mkdir()
        _, kabul, bekleyen = await _oku(hedef / f"{adi}.{uzanti}", klasor, monkeypatch)
        sonuc[uzanti] = (imza(kabul, bekleyen), {(r.get("direction_file") or {}).get("reason") for r in bekleyen})
    assert sonuc["xlsx"] == sonuc["csv"], f"{ad}: XLSX CSV'den farklı"
    assert sonuc["pdf"] == sonuc["csv"], f"{ad}: konumlu PDF CSV'den farklı"


# ── gruplama kuralı ─────────────────────────────────────────────────────────────

def _satir(tarih: str, borc: str = "", alacak: str = "", bakiye: str = "", **ek: str) -> dict[str, str]:
    return {"tarih": tarih, "aciklama": "x", "borc": borc, "alacak": alacak, "bakiye": bakiye, **ek}


def _bolumler(rows: list[dict[str, str]]) -> list[list[int]] | None:
    from app.services.ingest.hesap_gruplari import (
        bolumler,  # yeni modül: davranış testleri eski kodda da toplanabilsin
    )

    return bolumler(rows)


def test_para_birimi_sutunu_satirlari_hesap_ve_para_birimine_gore_boler() -> None:
    rows = [_satir("01.03.2026", "1,00", bakiye="9,00", **{"para birimi": p}) for p in ("TRY", "USD", "TRY", "USD")]
    assert _bolumler(rows) == [[0, 2], [1, 3]]


def test_ayni_para_birimli_iki_hesap_iban_sutunuyla_bolunur() -> None:
    rows = [_satir("01.03.2026", "1,00", bakiye="9,00", iban=i, **{"para birimi": "TRY"}) for i in ("TR01", "TR02", "TR01")]
    assert _bolumler(rows) == [[0, 2], [1]]


def test_blok_basligi_sonraki_satirlari_adlandirir_ve_sayfa_notu_blogu_bozmaz() -> None:
    rows = [{"tarih": "Para Birimi: TRY", "aciklama": "", "borc": "", "alacak": "", "bakiye": ""},
            _satir("01.03.2026", "1,00", bakiye="9,00"),
            {"tarih": "Sayfa 1 / 2", "aciklama": "", "borc": "", "alacak": "", "bakiye": ""},
            _satir("02.03.2026", "1,00", bakiye="8,00"),
            {"tarih": "Para Birimi: USD", "aciklama": "", "borc": "", "alacak": "", "bakiye": ""},
            _satir("03.03.2026", "1,00", bakiye="7,00")]
    assert _bolumler(rows) == [[0, 1, 2, 3], [4, 5]]


@pytest.mark.parametrize("rows", [
    # tek para birimi: bölünecek bir şey yok
    [_satir("01.03.2026", "1,00", bakiye="9,00", **{"para birimi": "TRY"})] * 3,
    # hiçbir sütun ya da başlık yok: dosya hangi satırın hangisine ait olduğunu söylemiyor
    [_satir("01.03.2026", "1,00", bakiye="9,00")] * 3,
    # para birimi yalnız bazı satırlarda yazılı: yazılmayan satır yerleştirilemez, dosya bölünmez
    [_satir("01.03.2026", "1,00", bakiye="9,00", **{"para birimi": "TRY"}), _satir("02.03.2026", "1,00", bakiye="8,00", **{"para birimi": "USD"}),
     _satir("03.03.2026", "1,00", bakiye="7,00")],
])
def test_dosya_hangi_satirin_hangi_hesaba_ait_oldugunu_soylemiyorsa_bolunmez(rows: list[dict[str, str]]) -> None:
    assert _bolumler(rows) is None


def test_bir_blok_basligi_birden_cok_para_birimi_anarsa_bloklar_ayirt_edilemez() -> None:
    rows = [{"tarih": "TRY ve USD hesapları", "aciklama": "", "borc": "", "alacak": "", "bakiye": ""},
            _satir("01.03.2026", "1,00", bakiye="9,00"), _satir("02.03.2026", "1,00", bakiye="8,00")]
    assert _bolumler(rows) is None


def test_iban_okuyucusu_bir_tek_iban_dondurur() -> None:
    from app.parsers.hesap_kimligi import iban_in

    assert iban_in("Para Birimi: USD   IBAN: TR00 0000 0000 0000 0000 0000 02") == "TR00" + "0" * 20 + "02"
    assert iban_in("TR00 0000 0000 0000 0000 0000 01 ve TR00 0000 0000 0000 0000 0000 02") == ""   # iki hesap: hiçbiri seçilmez
    assert iban_in("hesap yok") == ""


# ── "Devir Bakiye": metin yolu, CSV ile aynı kural ──────────────────────────────

async def test_metin_yolunda_devir_bakiye_satiri_hareket_sayilmaz_soruya_donmez(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    ad = "29_pdf_satir_tek_isaretli_bakiyeli_devirli.pdf"
    t = truth[ad]
    patch, kabul, bekleyen = await _oku(hedef / ad, tmp_path, monkeypatch)
    assert patch["ingest_counts"]["pdf_yolu"] == "metin"
    assert bekleyen == [], [r.get("hold_reasons") for r in bekleyen]
    from collections import Counter

    assert Counter(_anahtar(r) for r in kabul) == Counter((d, a, y, p) for d, a, y, p in t["satirlar"])
    assert all("devir" not in str(r.get("description")).lower() for r in kabul)       # Devir satırı hareket değil
    assert any("Devir" in s["description"] and "devir bakiyesi olarak okundu" in s.get("reason", "") for s in patch["ingest_counts"]["summary_lines"])


# ── soru metinleri düz Türkçe ───────────────────────────────────────────────────

async def test_ilk_satir_sorusu_hangi_satir_neden_ve_iki_secenegi_soyler(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, _t = korpus
    _, kabul, bekleyen = await _oku(hedef / "08_isaretsiz_tutar_yalniz_bakiye_devirsiz.csv", tmp_path, monkeypatch)
    assert len(kabul) == 7 and len(bekleyen) == 1
    assert bekleyen[0]["hold_reasons"] == ["balance_chain_start"]
    metin = REASON_TEXT["balance_chain_start"]
    assert "ilk satırı" in metin                       # hangi satır
    assert "öncesinde karşılaştıracak bakiye olmadığı" in metin   # neden
    assert "giriş ya da çıkış seçip kabul" in metin and "reddedebilirsiniz" in metin   # iki seçenek


def test_bekleme_nedeni_metinlerinde_teknik_sozcuk_yok() -> None:
    for kod in ("balance_chain_start",):
        for yasak in ("segment", "chain", "null", "none", "hold", "reason"):
            assert yasak not in REASON_TEXT[kod].lower()
