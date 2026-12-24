"""Devir ve toplam satırları sessizce hareket sayılmaz; gerçek hareket de devir/toplam sanılmaz (app/services/ingest/supheli_satir.py)."""
from __future__ import annotations

import unicodedata
from typing import Any

import pytest

from app.models.held_transaction import HeldTransaction
from app.parsers.satir_adi import KISMI, TAM, devir_adi, toplam_adi
from app.services.held_rows import describe
from app.services.ingest.supheli_satir import MIN_ALONE, MIN_NAMED, supheli_satirlar
from tests.test_prova6_acilis_satiri import oku

DEVIR = [
    "Devir", "DEVİR", "DEVIR", "devır", "Devri", "Devreden", "Devir Bakiye", "Devir Bakiyesi", "DEVİR BAKİYESİ", "DEVIR BAKIYESI",
    "devir bakiyesi", "Devir Bakiyeniz", "Bakiye Devri", "Devreden Bakiye", "DEVREDEN BAKİYE", "Devrolunan Bakiye", "Devir Tutarı",
    "Önceki Dönem Devri", "ONCEKI DONEM DEVRI", "Önceki Dönemden Devreden Bakiye", "Önceki aydan devir", "Geçen Yıldan Devir",
    "Bir önceki ay devir bakiyesi", "Açılış Bakiyesi", "AÇILIŞ BAKİYESİ", "Acilis Bakiye", "Açılış", "Dönem Başı Bakiye",
    "DÖNEM BAŞI BAKİYESİ", "Dönem Başı Devir", "Ay başı bakiyesi", "Mart Ayı Devir Bakiyesi", "Şubat 2026 devri",
    "Devir Bakiyesi: 100.000,00 TL", "01.03.2026 tarihli devir bakiyesi", "Devir Bakiyesi (Önceki Ay)", "Önceki bakiye",
    "0012345 nolu hesap devir bakiyesi", "KURGU LTD devir bakiyesi", "Sonraki aya devir", "Opening Balance", "Balance brought forward",
    "Önceki Ekstre Bakiyesi", "ÖNCEKİ EKSTRE BAKİYESİ", "Önceki Hesap Özeti Bakiyesi", "Bir önceki ekstreden devir", "Devir Eden Bakiye",
    "DEVİR EDEN BAKİYE", "Devredilen Bakiye", "KURGU LTD devir eden bakiye", "Önceki sayfadan nakil", "Sonraki sayfaya nakil", "D E V İ R",
    "Carried Forward", "CARRIED FORWARD", "Brought Forward", "Carried over", "Balance Carried Forward", "Balance c/f", "BALANCE B/F",
    "Bal. B/Fwd", "Beginning Balance", "Starting balance", "Previous Statement Balance", "Opening Balance as of 01.03.2026", "Opening balance TRY",
]
DEVIR_DEGIL = [
    "Devir teslim ücreti", "Devir Ltd. ödeme", "DEVİR LTD ŞTİ", "Devir İnşaat A.Ş.", "Devir fatura ödemesi", "Devreden KDV",
    "Devreden KDV iadesi", "İşyeri devir bedeli", "Araç devri noter", "Devre mülk aidatı", "Devriye Güvenlik", "Devri Alem Turizm",
    "Hat devir ücreti", "Hisse devri ödemesi", "Açılış organizasyonu", "Mağaza açılış çiçeği", "Açılış Reklam Ltd",
    "Önceki dönem bakiye ödemesi", "Devir bakiyesi ödemesi KURGU LTD", "Geçen ay kirası", "Bakiye ödemesi", "Kira", "", "EFT 123456",
    "KURGU MÜŞTERİ TAHSİLATI",
    "Önceki ekstre bakiyesi ödemesi", "Önceki ekstre borcu", "Ekstre ödemesi", "Önceki dönem borcu", "Nakil", "Evden eve nakil", "Nakil bedeli",
    "Devir eden abonelik", "KURGU FORWARD LOJİSTİK", "Forward", "Carry Cargo", "Previous balance payment", "Balance payment invoice 12",
    "Opening ceremony", "Balance Pilates", "KURGU B F", "Carried goods freight",
]
TOPLAM = [
    "Toplam", "TOPLAM", "Toplam Giriş", "Aylık Gelen Özeti", "Aylık Giden Özeti", "AYLIK GİDEN ÖZETİ", "Mart Ayı Toplam Çıkış",
    "Genel Toplam", "Ara Toplam", "Dönem Toplamı", "Gelenler Toplamı (12 adet)", "Hesap Özeti", "Toplam İşlem Tutarı", "Yekûn",
    "Nakli Yekûn", "Sayfa Toplamı", "Kapanış Bakiyesi", "Dönem Sonu Bakiyesi", "Kalan Bakiye", "Grand Total",
    "T O P L A M", "Ekstre Bakiyesi", "Kullanılabilir Bakiye", "Mevcut Bakiye", "Günlük Bakiye", "Ending Balance", "Closing Balance TRY",
    "Available balance", "Statement Balance",
]
TOPLAM_DEGIL = ["Kira", "Toplu ödeme", "Topla Market", "KURGU POS GÜN SONU", "Bakiye ödemesi", "Maaş ödemesi", "Özetim Yayıncılık", "Kullanılabilir alan kirası",
                "Balance Pilates", "Statement fee", "Closing dinner"]
YARIM = ["Toplam fatura ödemesi", "Özet Yayıncılık", "Total Wireless", "Genel Giderler Ödemesi", "Dönem aidatı", "Ay Sonu Net Hareket", ""]


@pytest.mark.parametrize("ad", DEVIR)
def test_devir_adlari_butun_yazimlariyla_taniniyor(ad: str) -> None:
    assert devir_adi(ad)
    assert devir_adi(unicodedata.normalize("NFD", ad))     # harf ve işareti ayrı yazılmış dosya
    assert devir_adi(f"  {ad.replace(' ', '  ')} ")


@pytest.mark.parametrize("ad", DEVIR_DEGIL)
def test_gercek_hareketin_adi_devir_sanilmiyor(ad: str) -> None:
    assert not devir_adi(ad)


@pytest.mark.parametrize("ad", TOPLAM)
def test_toplam_adlari(ad: str) -> None:
    assert toplam_adi(ad) == TAM


@pytest.mark.parametrize("ad", TOPLAM_DEGIL)
def test_toplam_olmayan_adlar(ad: str) -> None:
    assert toplam_adi(ad) is None


@pytest.mark.parametrize("ad", YARIM)
def test_yarim_ad_tek_basina_yetmiyor(ad: str) -> None:
    assert toplam_adi(ad) == KISMI


def test_uzun_metin_ad_degildir() -> None:
    assert not devir_adi("devir " * 60) and toplam_adi("toplam " * 60) is None


# ── yapısal kural ────────────────────────────────────────────────────────────────────────────────

def _s(ad: str, tutar: int, yon: str | None = "income", para: str | None = "TRY", **kw: Any) -> dict[str, Any]:
    return {"description": ad, "amount_cents": tutar, "type": yon, "currency": para, **kw}


def _g(*tutarlar: int, yon: str = "income", para: str = "TRY") -> list[dict[str, Any]]:
    return [_s(f"KURGU {chr(65 + i)}", t, yon, para) for i, t in enumerate(tutarlar)]


def _toplamlar(rows: list[dict[str, Any]]) -> set[int]:
    devir, toplam = supheli_satirlar(rows)
    assert not devir
    return set(toplam)


def test_adsiz_toplam_esigi_uc_satir() -> None:
    assert (MIN_NAMED, MIN_ALONE) == (2, 3)
    assert _toplamlar([*_g(100, 250, 400), _s("KURGU XYZ", 750)]) == {3}
    assert _toplamlar([_s("KURGU XYZ", 750), *_g(100, 250, 400)]) == {0}
    assert _toplamlar([*_g(100, 250), _s("KURGU XYZ", 350)]) == set()          # üç satır: eşitlik tek başına yetmez
    assert _toplamlar([*_g(100, 250), *_g(10, 20, yon="expense"), _s("KURGU XYZ", 350)]) == set()    # aynı yönde yalnız iki satır


def test_iki_ve_uc_hareketli_dosyada_esit_tutarlar_hareket() -> None:
    assert _toplamlar(_g(500, 500)) == set()
    assert _toplamlar([*_g(500), *_g(500, yon="expense")]) == set()
    assert _toplamlar([_s("Dönem aidatı", 500), *_g(500)]) == set()             # tek satıra eşitlik toplam değildir
    assert _toplamlar(_g(500, 500, 500, 500)) == set()                          # aynı tutarlı hareketler


def test_adi_yarim_tanidik_satir_aritmetikle_soruluyor() -> None:
    assert _toplamlar([*_g(100, 250), _s("Gelen kayıtların toplam satırı", 350)]) == {2}
    assert _toplamlar([*_g(100, 250), _s("", 350)]) == {2}                      # adsız satır
    assert _toplamlar([*_g(100, 250), _s("Toplam fatura ödemesi", 351)]) == set()
    assert _toplamlar([*_g(100, 250, 400), _s("Genel Giderler Ödemesi", 300)]) == set()


def test_adi_butunuyle_toplam_olan_satir_tutar_tutmasa_da_soruluyor() -> None:
    """Dosyada okunamayan bir satır varsa eşitlik tutmaz; ad yine de toplam diyor."""
    assert _toplamlar([*_g(100, 250), _s("Aylık Gelen Özeti", 999)]) == {2}


def test_iki_yonun_toplami_ve_net() -> None:
    hareket = [*_g(100, 250, 400), *_g(30, 40, 50, yon="expense")]
    assert _toplamlar([*hareket, _s("X", 750), _s("Y", 120, "expense")]) == {6, 7}
    assert _toplamlar([*hareket, _s("Ay Sonu Net Hareket", 630)]) == {6}
    assert _toplamlar([*hareket, _s("Kasaya devredilen para", 630, "expense")]) == set()    # hesabı sıfırlayan gerçek çıkış


def test_ara_toplamlar_ve_genel_toplam() -> None:
    rows = [*_g(100, 250), _s("Mart şube toplam", 350), *_g(40, 60), _s("Nisan şube toplam", 100), _s("Şubeler genel", 450)]
    assert _toplamlar(rows) == {2, 5, 6}


def test_para_birimleri_toplanmiyor() -> None:
    assert _toplamlar([*_g(100, 250), *_g(400, para="USD"), _s("KURGU XYZ", 750)]) == set()
    assert _toplamlar([*_g(100, 250, 400), _s("KURGU XYZ", 750, para="USD")]) == set()


def test_yon_sorusu_bekleyen_dosyada_da_isaretleniyor() -> None:
    """Dosyanın yön sorusu yanıtlanınca toplam satırı onunla birlikte sessizce girmesin."""
    def bekler(r: dict[str, Any]) -> dict[str, Any]:
        return {**r, "type": None, "direction_file": {"read": r["type"]}}
    assert _toplamlar([bekler(r) for r in [*_g(100, 250, 400), _s("KURGU XYZ", 750)]]) == {3}


def test_bakiyesi_tutan_satir_sorulmuyor() -> None:
    def bakiyeli(tutarlar: list[tuple[str, int]], ters: bool = False) -> list[dict[str, Any]]:
        b, out = 1000, []
        for ad, t in tutarlar:
            b += t
            out.append(_s(ad, abs(t), "income" if t > 0 else "expense", balance_cents=b))
        return out[::-1] if ters else out
    gercek = [("A", 100), ("B", 250), ("C", 400), ("Devir", 750), ("D", -30), ("Toplam Ödeme", -20)]
    for ters in (False, True):
        assert supheli_satirlar(bakiyeli(gercek, ters)) == (set(), {})
    sahte = bakiyeli(gercek[:3])
    assert _toplamlar([*sahte, _s("X", 750, balance_cents=sahte[-1]["balance_cents"])]) == {3}      # bakiye kımıldamadı


def test_hesap_kodlu_ve_belge_numarali_satir_sorulmuyor() -> None:
    for alan in ("account_code", "document_id"):
        assert _toplamlar([*_g(100, 250, 400), _s("KURGU XYZ", 750, **{alan: "600"})]) == set()


# ── dosyadan ─────────────────────────────────────────────────────────────────────────────────────

GC = "Tarih;Açıklama;Giriş;Çıkış"
HAREKET = ["02.03.2026;KURGU A;12.500,00;", "05.03.2026;KURGU KİRA;;7.500,00", "13.03.2026;KURGU B;3.480,50;", "16.03.2026;KURGU C;;250,00",
           "20.03.2026;KURGU D;1.000,00;"]


async def _dosya(tmp_path: Any, monkeypatch: Any, *satirlar: str) -> dict[str, Any]:
    return await oku("\n".join([GC, *satirlar]) + "\n", tmp_path, monkeypatch)


@pytest.mark.parametrize("ad", ["Devir Bakiyesi", "DEVİR BAKİYESİ", "Önceki Dönem Devri", "Dönem Başı Bakiyesi", "Mart ayı devir bakiyesi", "Devreden Bakiye"])
async def test_devir_satiri_toplama_girmiyor_soruluyor(ad: str, tmp_path: Any, monkeypatch: Any) -> None:
    s = await _dosya(tmp_path, monkeypatch, f"01.03.2026;{ad};100.000,00;", *HAREKET)
    assert (s["giris"], s["cikis"], len(s["kabul"])) == (1_698_050, 775_000, 5)
    assert [(r["description"], r["hold_reasons"]) for r in s["bekleyen"]] == [(ad, ["opening_or_deposit"])]


async def test_toplam_satirlari_toplama_girmiyor_nedeni_yaziyor(tmp_path: Any, monkeypatch: Any) -> None:
    s = await _dosya(tmp_path, monkeypatch, *HAREKET, "31.03.2026;Aylık Gelen Özeti;16.980,50;", "31.03.2026;Aylık Giden Özeti;;7.750,00")
    assert (s["giris"], s["cikis"], len(s["kabul"])) == (1_698_050, 775_000, 5)
    assert [r["hold_reasons"] for r in s["bekleyen"]] == [["summary_suspect"]] * 2
    assert all("Bu satır toplam satırı gibi görünüyor" in r["raw_text"] for r in s["bekleyen"])
    # The screen's short reason and its evidence come as codes (services/held_rows.describe), not only inside the raw text.
    satirlar = [describe(HeldTransaction(id="h", job_id="j", payload=r)) for r in s["bekleyen"]]
    assert [x["reason_labels"] for x in satirlar] == [["toplam satırı gibi görünüyor"]] * 2
    assert [x["summary_evidence"] for x in satirlar] == [{"code": "name", "count": 0}] * 2
    assert not s["sayim"]["unaccounted"]


async def test_gercek_hareketler_kabulde_kaliyor(tmp_path: Any, monkeypatch: Any) -> None:
    ek = ["21.03.2026;Devir teslim ücreti;;900,00", "22.03.2026;Devir Ltd. ödeme;;1.100,00", "23.03.2026;Toplam fatura ödemesi;;333,00",
          "24.03.2026;Özet Yayıncılık;;77,00", "25.03.2026;Devreden KDV iadesi;412,00;"]
    s = await _dosya(tmp_path, monkeypatch, *HAREKET, *ek)
    assert len(s["kabul"]) == 10 and s["bekleyen"] == []
