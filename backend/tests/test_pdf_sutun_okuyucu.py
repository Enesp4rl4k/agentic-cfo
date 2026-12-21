"""PDF sütun okuyucu: metin PDF'in tablosu kelimelerin KONUMUNDAN kurulur ve XLSX'in yolundan geçer.

Sınama ölçüsü gerçektir (`tests/fixtures/ekstre_sekil_sinamasi/uret.py` her dosyanın doğru toplamını hareket listesinden hesaplar):
  * konumlu PDF, aynı tablonun XLSX'iyle AYNI sonucu verir: XLSX'te soruyla bekleyen şekil PDF'te de bekler, okunan okunur;
  * kabul edilen hiçbir satır gerçekle çelişmez; Borç/Alacak ters ihracat PDF'te de sessizce çevrilmez;
  * çok sayfalı PDF'te yinelenen başlık, sayfa üst/alt bilgisi ve TOPLAM satırı hareket olmaz; sarılan açıklama tek satırdır;
  * sütun yapısı olmayan PDF (tek metin satırı) eskisi gibi metin yolundan okunur ve sonuç hangi yolun kullanıldığını söyler.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

from app.services.ingest.pdf_tablo import tablo_kur
from tests.ekstre_yol import dogrudan, imza

URET = Path(__file__).resolve().parent / "fixtures" / "ekstre_sekil_sinamasi" / "uret.py"

KONUMLU = [
    "16_pdf_borc_alacak_bakiyeli", "17_pdf_tek_isaretli_bakiyeli_devirsiz", "18_pdf_tek_isaretli_bakiyeli_devirli",
    "19_pdf_borc_alacak_bakiyesiz", "23_pdf_cok_sayfali_baslik_tekrari_toplamli", "24_pdf_sag_hizali_genis_aralikli_tek_isaretli",
    "25_pdf_aciklama_iki_satir_borc_alacak_bakiyeli", "26_pdf_sag_hizali_borc_alacak_bakiyesiz",
    "27_pdf_cok_sayfali_tek_isaretli_bakiyesiz", "28_pdf_sag_hizali_borc_alacak_ters_ihracat",
]


def _uret():
    spec = importlib.util.spec_from_file_location("ekstre_sekil_uret_pdf", URET)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def korpus(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    hedef = tmp_path_factory.mktemp("pdf_sutun")
    return hedef, _uret().uret(hedef)


async def _oku(yol: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    patch, kabul, bekleyen = await dogrudan(yol, "TRY", tmp_path, monkeypatch)
    return patch, kabul, bekleyen


@pytest.mark.parametrize("ad", KONUMLU)
async def test_konumlu_pdf_ayni_tablonun_xlsxi_ile_ayni_sonucu_verir(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Sütun bilinince PDF, XLSX'in kazandığı kanıtın aynısını kazanır, fazlasını değil: soruyla bekleyen şekil beklemeye devam eder."""
    hedef, truth = korpus
    mod = _uret()
    satirlar, _g, _b = mod.kurucular()[ad][1]()
    xlsx = tmp_path / "xlsx" / f"{ad}.xlsx"
    xlsx.parent.mkdir()
    mod.yaz_xlsx(xlsx, satirlar)
    for alt in ("a", "b"):
        (tmp_path / alt).mkdir()
    _, xk, xb = await _oku(xlsx, tmp_path / "a", monkeypatch)
    _, pk, pb = await _oku(hedef / f"{ad}.pdf", tmp_path / "b", monkeypatch)
    assert imza(pk, pb) == imza(xk, xb), f"{ad}: PDF ve XLSX farklı sonuç verdi"
    assert {(r.get("direction_file") or {}).get("reason") for r in pb} == {(r.get("direction_file") or {}).get("reason") for r in xb}
    assert truth[f"{ad}.pdf"]["beklenen"] == ("okunur" if xk else "bekler")   # üretici beklentisi XLSX'in gösterdiğiyle uyumlu


@pytest.mark.parametrize("ad", KONUMLU)
async def test_konumlu_pdf_sutunlardan_okundu_ve_sonuc_bunu_soyler(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, _t = korpus
    patch, _k, _b = await _oku(hedef / f"{ad}.pdf", tmp_path, monkeypatch)
    assert patch["ingest_counts"]["pdf_yolu"] == "sutun"


@pytest.mark.parametrize("ad", [
    "20_pdf_satir_borc_alacak_bakiyesiz", "21_pdf_satir_borc_alacak_bakiyeli", "22_pdf_satir_tek_isaretli_bakiyeli",
])
async def test_sutun_yapisi_olmayan_pdf_eskisi_gibi_metin_yolundan_okunur(ad: str, korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tek metin satırı olarak yazılmış tablo: sütun konumu güvenilir değil, tablo kurulmaz, metin yolu (bakiye zinciri) okur."""
    hedef, _t = korpus
    patch, _k, _b = await _oku(hedef / f"{ad}.pdf", tmp_path, monkeypatch)
    assert patch["ingest_counts"]["pdf_yolu"] == "metin"


async def test_cok_sayfali_pdfte_baslik_tekrari_ust_alt_bilgi_ve_toplam_hareket_olmaz(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    ad = "23_pdf_cok_sayfali_baslik_tekrari_toplamli.pdf"
    patch, kabul, bekleyen = await _oku(hedef / ad, tmp_path, monkeypatch)
    assert len(kabul) == truth[ad]["satir"] == 8 and bekleyen == []
    for r in [*kabul, *bekleyen]:
        yazi = f"{r.get('description')} {r.get('raw_text')}".lower()
        assert not any(x in yazi for x in ("sayfa", "devam", "toplam", "tarih ")), yazi
    c = patch["ingest_counts"]
    assert c["header_repeats"] == 2 and c["summary_skipped"] == 1     # 3 sayfa: iki yinelenen başlık, bir TOPLAM satırı: ikisi de sayıldı


async def test_sarilan_aciklama_tek_satira_birlesir(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    ad = "25_pdf_aciklama_iki_satir_borc_alacak_bakiyeli.pdf"
    _p, kabul, bekleyen = await _oku(hedef / ad, tmp_path, monkeypatch)
    assert bekleyen == [] and len(kabul) == truth[ad]["satir"]
    mod = _uret()
    assert {r["description"] for r in kabul} == {mod.pdf_metni(x[1]) for x in mod.HAREKET}


async def test_devirli_pdfte_devir_satiri_hareket_sayilmaz(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    ad = "18_pdf_tek_isaretli_bakiyeli_devirli.pdf"
    patch, kabul, bekleyen = await _oku(hedef / ad, tmp_path, monkeypatch)
    assert len(kabul) == truth[ad]["satir"] and bekleyen == []
    assert not any("devir" in str(r.get("description")).lower() for r in kabul)
    assert patch["ingest_counts"]["summary_skipped"] == 1


async def test_ters_ihracat_pdf_isareti_sessizce_cevrilmez_soru_sorulur(korpus, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hedef, truth = korpus
    ad = "28_pdf_sag_hizali_borc_alacak_ters_ihracat.pdf"
    _p, kabul, bekleyen = await _oku(hedef / ad, tmp_path, monkeypatch)
    assert kabul == [] and len(bekleyen) == truth[ad]["satir"]
    assert {r["direction_file"]["reason"] for r in bekleyen} == {"balance_contradicts"}
    assert all(r["direction_file"]["read"] != r["direction_file"]["balance"] for r in bekleyen)


# ── tablo kurucusu: konumlardan, doğrudan ───────────────────────────────────────────────────────────────

def _kelime(x0: float, y: float, metin: str, genislik: float | None = None) -> list[Any]:
    return [x0, y, x0 + (genislik if genislik is not None else 4.5 * len(metin)), y + 9.0, metin]


def _sayfa(satirlar: list[list[tuple[float, str]]], y0: float = 60.0) -> list[list[Any]]:
    return [_kelime(x, y0 + 13 * i, t) for i, s in enumerate(satirlar) for x, t in s]


BASLIK = [(30, "Tarih"), (95, "Açıklama"), (300, "Borç"), (370, "Alacak"), (440, "Bakiye")]


def test_tam_tablo_kurulur_bos_hucre_bos_kalir() -> None:
    sayfa = _sayfa([BASLIK, [(30, "01.03.2026"), (95, "Kira"), (300, "4.500,00"), (440, "5.500,00")],
                    [(30, "02.03.2026"), (95, "Tahsilat"), (370, "1.000,00"), (440, "6.500,00")]])
    tablo, atilan = tablo_kur([sayfa]) or (None, 0)
    assert tablo is not None and atilan == 0
    assert tablo.basliklar == ["Tarih", "Açıklama", "Borç", "Alacak", "Bakiye"]
    assert tablo.satirlar == [["01.03.2026", "Kira", "4.500,00", "", "5.500,00"], ["02.03.2026", "Tahsilat", "", "1.000,00", "6.500,00"]]


def test_tutarli_ama_tarihsiz_satir_dusmez_okuyucuya_verilir() -> None:
    sayfa = _sayfa([BASLIK, [(30, "01.03.2026"), (95, "Kira"), (300, "4.500,00"), (440, "5.500,00")],
                    [(95, "Aynı gün havale"), (370, "1.000,00"), (440, "6.500,00")]])
    tablo, _ = tablo_kur([sayfa]) or (None, 0)
    assert tablo is not None and tablo.satirlar[1] == ["", "Aynı gün havale", "", "1.000,00", "6.500,00"]


def test_iki_baslik_hucresi_ayni_sutunda_ise_tablo_kurulmaz() -> None:
    """Borç ve Alacak başlıkları arasında hiçbir veri satırı boşluk bırakmıyorsa sınırı kimse yerleştiremez: metin yolu."""
    baslik = [(30, "Tarih"), (95, "Açıklama"), (300, "Borç"), (322, "Alacak"), (440, "Bakiye")]
    sayfa = _sayfa([baslik, [(30, "01.03.2026"), (95, "Kira"), (300, "4.500,00"), (440, "5.500,00")],
                    [(30, "02.03.2026"), (95, "Tahsilat"), (330, "1.000,00"), (440, "6.500,00")]])
    assert tablo_kur([sayfa]) is None


def test_ikinci_farkli_baslik_varsa_tablo_kurulmaz() -> None:
    sayfa = _sayfa([BASLIK, [(30, "01.03.2026"), (95, "Kira"), (300, "4.500,00"), (440, "5.500,00")],
                    [(30, "Tarih"), (95, "Açıklama"), (300, "Tutar"), (440, "Bakiye")],
                    [(30, "02.03.2026"), (95, "Tahsilat"), (300, "1.000,00"), (440, "6.500,00")]])
    assert tablo_kur([sayfa]) is None


def test_tarih_ve_aciklama_sutunu_olmayan_tablo_ekstre_sayilmaz() -> None:
    """Bir faturanın kalem tablosu (tarih yok): ekstre tablosu gibi okunmaz."""
    sayfa = _sayfa([[(30, "Açıklama"), (200, "Miktar"), (300, "Tutar"), (400, "Bakiye")],
                    [(30, "01.03.2026"), (200, "2"), (300, "4.500,00"), (400, "5.500,00")]])
    assert tablo_kur([sayfa]) is None


def test_metin_katmani_olmayan_sayfa_tablo_kurmayi_engeller(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Taranmış (resim) bir sayfa: kelime yok. Tablo yalnız metinli sayfalardan kurulsaydı o sayfanın hareketleri sessizce kaybolurdu."""
    from types import SimpleNamespace

    from app.services.ingest import pdf_tablo
    from app.services.ingest.okuma import ReadLedger

    tam = _sayfa([BASLIK, [(30, "01.03.2026"), (95, "Kira"), (300, "4.500,00"), (440, "5.500,00")]])
    monkeypatch.setattr("app.services.ocr_service.extract_text_from_pdf", lambda _p: SimpleNamespace(metadata={"pdf_kelimeler": [tam, []]}))
    ledger = ReadLedger()
    assert pdf_tablo.pdf_tablolari("x.pdf", ledger) == [] and ledger.pdf_yolu == "metin"
    monkeypatch.setattr("app.services.ocr_service.extract_text_from_pdf", lambda _p: SimpleNamespace(metadata={"pdf_kelimeler": [tam]}))
    ledger = ReadLedger()
    assert len(pdf_tablo.pdf_tablolari("x.pdf", ledger)) == 1 and ledger.pdf_yolu == "sutun"
