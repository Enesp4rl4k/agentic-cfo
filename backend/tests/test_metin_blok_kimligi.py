"""Her bekleyen satır, çok hesaplı metin PDF'inde hangi hesap bloğunda durduğunu taşır (`hesap_blogu`): toplu para birimi seçimi buna dayanır.

Bloklar yalnız dosyanın kendi kanıtından kesilir (öncekinin devamı olmayan ortadaki devir; arada para birimi söyleyen yeni başlık;
başlıklarla bölünen hesaplar); kesim yeri bilinmiyorsa HİÇBİR satıra blok yazılmaz ve dosya tek bütün olarak sorulur.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from app.services.ingest.metin_blok_kimligi import bloklara_ayir
from tests.ekstre_yol import dogrudan

URET = Path(__file__).resolve().parent / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"


@pytest.fixture(scope="module")
def uret(tmp_path_factory: pytest.TempPathFactory) -> Any:
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret_blok", URET)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.hedef = tmp_path_factory.mktemp("blok_kimligi")
    return mod


def _yaz(uret: Any, ad: str, satirlar: list[list[str]]) -> Path:
    yol = uret.hedef / f"{ad}.pdf"
    uret.yaz_pdf_satir(yol, satirlar)
    return yol


async def test_ortadaki_ikinci_devir_dosyayi_iki_bloga_boler_ve_dolar_satirlari_ikinci_bloktadir(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    yol = _yaz(uret, "iki_hesap_basliksiz", uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS), ("Dolar Hesabı", uret.HAREKET_USD, uret.ACILIS_USD)], False))
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert kabul == [] and bekleyen
    bloklar = [r["hesap_blogu"]["no"] for r in bekleyen]
    assert sorted(set(bloklar)) == [1, 2] and bloklar == sorted(bloklar)       # dosya sırasında, kesintisiz
    assert {r["description"] for r in bekleyen if "Export" in r["description"] and r["hesap_blogu"]["no"] == 2} == {"Export payment ACME FAKE INC", "Export payment FAKE CO"}


async def test_arada_para_birimi_soyleyen_baslik_ikinci_blogu_baslatir_ve_adini_tasir(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    satirlar = uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS)], False, devirli=True)
    satirlar += [["Dolar Hesabı"], *uret._metin_satirlari([("", uret.HAREKET_USD, uret.ACILIS_USD)], False, devirli=False)[3:]]
    yol = _yaz(uret, "baslik_ortada_blok", satirlar)
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert kabul == [] and bekleyen
    assert sorted({r["hesap_blogu"]["no"] for r in bekleyen}) == [1, 2]
    adlar = {r["hesap_blogu"]["ad"] for r in bekleyen if r["hesap_blogu"]["no"] == 2}
    assert len(adlar) == 1 and next(iter(adlar)).startswith("Dolar Hesab")      # PDF yazı tipi "ı"yı "i" yazabilir


async def test_tek_hesapli_dosyada_satirlar_bloksuz_ve_kabul_edilir(uret: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    yol = _yaz(uret, "tek_hesap_blok", uret._metin_satirlari([("TL Hesabı", uret.HAREKET, uret.ACILIS)], False))
    _, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    assert kabul and bekleyen == [] and not any("hesap_blogu" in r for r in kabul)


def test_kesim_yeri_bilinmiyorsa_hicbir_satira_blok_yazilmaz() -> None:
    rows = [{"description": "A", "balance_cents": 1}, {"description": "B", "balance_cents": 2}]
    assert bloklara_ayir("A\nB", rows, [0, 1], [None, None], set(), False) is None
    # başlıklara bölündü ama bir satır hiçbir başlığın altında değil: bütün dosya tek parça
    assert bloklara_ayir("", rows, [0, 1], [("", "TR1"), None], set(), True) is None
