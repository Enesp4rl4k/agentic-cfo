"""Metin yoluyla (sütunsuz) okunan PDF'te birden çok hesap görünüyorsa, para birimi dosyadan çıkarılamayan satırlar TL varsayılarak kabul EDİLMEZ.

Hata: başlıksız iki hesaplı (TL sonra USD) metin PDF'inde dolar satırları "TRY, varsayılan" olarak deftere giriyordu. Kural: dosya ikinci bir hesap
gösteriyorsa (ortada, öncekinin devamı olmayan ikinci devir bakiyesi; satırlar arasında para birimi söyleyen yeni başlık; başlıklarla bölünüp
para birimi söylemeyen hesap) para birimi yazmayan her satır tek soruyla bekler (`sheet_conflict` + `currency_unreadable`). Tek hesaplı sade
TL ekstresi AYNEN eskisi gibidir (varsayılan taban para birimi, işaretli).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from app.services.held_rows import REASON_TEXT
from app.services.ingest.metin_cok_hesap import KOD, bekle, kanit
from tests.ekstre_yol import dogrudan

URET = Path(__file__).resolve().parent / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"


def _uret() -> Any:
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret_para_varsayimi", URET)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def uret(tmp_path_factory: pytest.TempPathFactory) -> Any:
    mod = _uret()
    mod.hedef = tmp_path_factory.mktemp("para_varsayimi")
    return mod


def _yaz(uret: Any, ad: str, satirlar: list[list[str]]) -> Path:
    yol = uret.hedef / f"{ad}.pdf"
    uret.yaz_pdf_satir(yol, satirlar)
    return yol


def _hepsi_bekler(kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], adet: int) -> None:
    assert kabul == [], [(r["description"], r["currency"], r.get("currency_assumed")) for r in kabul]
    assert len(bekleyen) == adet
    for r in bekleyen:
        assert r["currency"] is None and not r.get("currency_assumed")
        assert {"sheet_conflict", "currency_unreadable"} <= set(r["hold_reasons"])
        assert r["currency_unreadable"] == KOD


# ── (1) üretici dosya: başlıksız iki hesap ────────────────────────────────────────────────────

async def test_basliksiz_iki_hesapli_metin_pdfinde_dolar_satirlari_tl_varsayilmaz(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    yol = _yaz(uret, "iki_hesap_basliksiz", uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS), ("Dolar Hesabı", uret.HAREKET_USD, uret.ACILIS_USD)], False))
    patch, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert patch["ingest_counts"]["pdf_yolu"] == "metin"
    # 8 TL + 4 USD hareketi: hiçbiri TRY değil, hiçbiri kabul edilmedi. İkinci hesabın Devir satırı hareket değil, açılış bakiyesidir:
    # ilk hesabınki gibi satırlardan ayrılır (blok_acilislari), bekleyen bir satır olarak kalmaz.
    _hepsi_bekler(kabul, bekleyen, 12)
    assert {r["description"] for r in bekleyen if "Export" in r["description"]} == {"Export payment ACME FAKE INC", "Export payment FAKE CO"}
    assert any("birden çok hesap" in n for n in patch["ingest_counts"]["notes"])    # dosya için tek açıklama
    assert sum(r["amount_cents"] or 0 for r in bekleyen if r["type"] == "income") > 0  # tutarlar ve yönler dokunulmadan duruyor


async def test_ortada_para_birimi_soyleyen_baslik_ustte_baslik_yokken_de_bekletir(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """TL hesabı başlıksız, ardından 'Dolar Hesabı' başlığı: başlığın üstündeki satırlar hiçbir başlığın altında değil (bölünmez);
    yine de dosya ikinci bir hesap gösteriyor."""
    satirlar = uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS)], False, devirli=True)
    satirlar += [["Dolar Hesabı"], *uret._metin_satirlari([("", uret.HAREKET_USD, uret.ACILIS_USD)], False, devirli=False)[3:]]
    yol = _yaz(uret, "baslik_ortada", satirlar)
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert kabul == [] and bekleyen and all("sheet_conflict" in r["hold_reasons"] and r["currency"] is None for r in bekleyen)


# ── (2) tek hesaplı sade ekstre eskisi gibi ───────────────────────────────────────────────────

async def test_tek_hesapli_sade_tl_ekstresi_taban_para_birimiyle_varsayilarak_kabul_edilir(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    yol = _yaz(uret, "tek_hesap", uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS)], False))
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert len(kabul) == 8 and bekleyen == []
    assert {r["currency"] for r in kabul} == {"TRY"} and all(r.get("currency_assumed") for r in kabul)


async def test_sayfa_devri_oncekinin_devami_oldugundan_ikinci_hesap_sayilmaz(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ortadaki devir satırı bir önceki satırın bakiyesine eşit (sayfa devri): tek hesap, eskisi gibi."""
    satirlar = uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS)], False)
    sonra = uret.bakiyeler(uret.ACILIS, uret.HAREKET)[3]
    satirlar.insert(3 + 1 + 4, ["03.03.2026", "Devir Bakiye", uret.sayi(sonra), uret.sayi(sonra)])
    yol = _yaz(uret, "sayfa_devri", satirlar)
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert not any("sheet_conflict" in r.get("hold_reasons", []) for r in bekleyen)
    assert kabul and {r["currency"] for r in kabul} == {"TRY"} and all(r.get("currency_assumed") for r in kabul)


async def test_ust_bilgide_ve_sayfa_basinda_ayni_para_birimi_tekrar_ederse_ikinci_hesap_sayilmaz(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    satirlar = uret._metin_satirlari([("Para Birimi: TRY", uret.HAREKET, uret.ACILIS)], True)
    satirlar.insert(3 + 1 + 1 + 4, ["Para Birimi: TRY"])
    yol = _yaz(uret, "baslik_tekrar", satirlar)
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert not any("sheet_conflict" in r.get("hold_reasons", []) for r in bekleyen)
    assert len(kabul) >= 7 and {r["currency"] for r in kabul} == {"TRY"}


# ── (3) kanıt işlevi ve bekletme ──────────────────────────────────────────────────────────────

def _satir(ack: str, bakiye: int | None, tutar: int = 100) -> dict[str, Any]:
    return {"description": ack, "balance_cents": bakiye, "amount_cents": tutar}


def test_ikinci_devir_yalniz_ortada_ve_iki_komsunun_da_devami_degilse_kanittir() -> None:
    rows = [_satir("Devir Bakiye", 1000), _satir("A", 1100), _satir("B", 1200), _satir("Devir Bakiye", 50), _satir("C", 150)]
    assert kanit("", rows, [None] * 5, False)
    rows[3]["balance_cents"] = 1200            # önceki satırın bakiyesi: sayfa devri
    assert kanit("", rows, [None] * 5, False) is None
    assert kanit("", rows[:3], [None] * 3, False) is None          # ilk satırdaki devir ikinci hesap değil
    assert kanit("", [*rows[:3], _satir("Devir Bakiye", 50)], [None] * 4, False) is None   # sonuncu satır: devamında satır yok


def test_bekle_para_birimi_yazan_satira_dokunmaz_ve_tek_not_yazar() -> None:
    rows: list[dict[str, Any]] = [{"currency": "USD"}, {"currency": None}, {"currency": ""}]
    notlar: list[str] = []
    assert bekle(rows, "kanıt", notlar) == 2 and rows[0] == {"currency": "USD"}
    assert len(notlar) == 1 and rows[1]["sheet_conflict"] and rows[2]["currency_unreadable"] == KOD
    assert bekle([{"currency": "TRY"}], "kanıt", notlar) == 0 and len(notlar) == 1


def test_kullaniciya_gosterilen_nedenler_listede_var() -> None:
    assert {"sheet_conflict", "currency_unreadable"} <= set(REASON_TEXT)
