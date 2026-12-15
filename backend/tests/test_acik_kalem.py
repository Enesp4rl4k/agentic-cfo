"""Açık fatura / cari vade listeleri: tanıma, önizleme = kayıt, toplam ve başlık satırları kalem olmaz, belirsizde ret.

Her fixture (`tests/fixtures/acik_kalem`, uydurma veri) iki yoldan okunur: önizleme (`veri_onizleme.onizle`) ve kayıt yolu
(`ekle._finansal_ekle` ile saklanan dosyanın `run_data_ingestion` ile okunması). İkisi aynı sayıyı, aynı tutarları ve aynı
sütun kararlarını vermelidir; önizlemenin "okundu" dediği sütundan başka hiçbir şeyden kalem alanı çıkmaz.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from app.api.veri_onizleme import onizle
from app.services.ingest import schemas as S
from app.services.ingest.ekle import Sahip
from app.services.ingest.recognize import KESIN, TANINMADI, tani
from tests.ekstre_yol import yukleme

KLASOR = Path(__file__).resolve().parent / "fixtures" / "acik_kalem"
# dosya -> (kalem sayısı, toplam/özet satırı sayısı, kalemlerin sahip olduğu alanlar)
BEKLENEN: dict[str, tuple[int, int]] = {
    "rapor_duzeni_1_cari_unvan_tur_alacak_borc.xlsx": (16, 0),
    "rapor_duzeni_2_tarih_aciklama_tur_gelir_gider.xlsx": (16, 0),
    "v01_baslik_satirli_toplamli_satis_alis.xlsx": (8, 1),
    "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx": (6, 1),
    "v03_noktalivirgul_cp1254_gelir_gider.csv": (6, 1),
    "v04_noktalivirgul_cp1254_borc_alacak_bakiye.csv": (5, 1),
    "v05_excel_seri_tarih_b_a.xlsx": (6, 0),
    "v06_buyuk_harf_baslik_metin_tutar.xlsx": (6, 1),
    "v07_virgullu_utf8_ingilizce_basliklar.csv": (5, 0),
    "v08_tutar_ve_kalan_birlikte.xlsx": (5, 0),
}
DOSYALAR = sorted(BEKLENEN)


def test_every_fixture_is_listed():
    assert sorted(p.name for p in KLASOR.iterdir()) == DOSYALAR


@pytest.mark.parametrize("ad", DOSYALAR)
def test_an_open_item_list_is_recognised_as_one(ad):
    t = tani((KLASOR / ad).read_bytes(), ad)
    assert (t.durum, t.tur) == (KESIN, S.ACIK_KALEM), t.ozet
    assert t.satir_sayisi == BEKLENEN[ad][0], "the count the page shows is the count the save keeps (no totals row)"
    assert "Bulut" not in t.ozet and "sunucu" not in t.ozet


async def _onizleme(ad: str) -> dict[str, Any]:
    sonuc = (await onizle(None, Sahip(None, "u"), [(ad, (KLASOR / ad).read_bytes())]))["dosyalar"][0]
    assert sonuc["durum"] == "onizleme", sonuc
    return sonuc["onizleme"]


@pytest.mark.parametrize("ad", DOSYALAR)
async def test_the_preview_is_what_gets_saved(ad, tmp_path, monkeypatch):
    kalem, toplam = BEKLENEN[ad]
    o = await _onizleme(ad)
    _patch, kabul, bekleyen = await yukleme(KLASOR / ad, None, tmp_path, monkeypatch)
    saved = [*kabul, *bekleyen]
    # the same count of items, the totals row never among them, the same amounts
    assert (o["sayilar"]["kabul"], o["sayilar"]["bekleyen"]) == (len(kabul), len(bekleyen))
    assert len(saved) == kalem == o["sayilar"]["kabul"] + o["sayilar"]["bekleyen"]
    assert o["sayilar"]["okunan"] == kalem + toplam
    assert sum(a["adet"] for a in o["atlanan"] if a["neden"] == "ozet_satiri") == toplam
    onizlenen = [(r["tutar_kurus"], r["tarih"]) for r in o["ornek"]]
    kaydedilen = [(r.get("amount_cents"), str(r.get("transaction_date"))[:10]) for r in kabul]
    assert onizlenen == kaydedilen[: len(onizlenen)]
    # what the preview says was read is exactly what the rows carry
    okunan = {e["alan"] for e in o["eslesme"]["eslesen"]}
    assert all(bool(r.get("document_id")) == ("fatura no" in okunan) for r in saved)
    assert all(bool(r.get("counterparty")) == ("cari" in okunan) for r in saved)
    assert all(bool(r.get("due_date") or r.get("due_date_unreadable")) == ("vade" in okunan) for r in saved)
    assert not [r for r in saved if "TOPLAM" in str(r.get("description", "")).upper() or "TOPLAM" in str(r.get("counterparty", "")).upper()]


@pytest.mark.parametrize("ad", DOSYALAR)
async def test_the_preview_names_every_column_it_read_and_every_one_it_kept(ad):
    o = await _onizleme(ad)
    roller = {e["alan"] for e in o["eslesme"]["eslesen"]}
    assert {"cari", "vade", "fatura no", "tarih"} <= roller
    assert not (roller & set(o["eslesme"]["tutulan"]))
    if ad.startswith("v08"):
        assert o["eslesme"]["tutulan"] == ["Tutar"] and "kalan" in roller      # the open amount is read, the invoice total is kept


async def test_a_layout_with_a_column_the_preview_does_not_know_creates_nothing_from_it(tmp_path, monkeypatch):
    """A bank-statement-shaped file with an invoice number and counterparty but a due column nobody knows ("Vade Günü")."""
    satirlar = ["Tarih,Açıklama,Tutar,Tür,Fatura No,Cari,Vade Günü"]
    satirlar += [f"2026-10-{d:02d},Satış {d},{1000 + d},Gelir,FT{d},Müşteri {d},30" for d in range(1, 6)]
    yol = tmp_path / "bilinmeyen_vade.csv"
    yol.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    o = (await onizle(None, Sahip(None, "u"), [(yol.name, yol.read_bytes())]))["dosyalar"][0]["onizleme"]
    assert "Vade Günü" in o["eslesme"]["tutulan"]
    _p, kabul, bekleyen = await yukleme(yol, None, tmp_path / "k", monkeypatch)
    assert not [r for r in [*kabul, *bekleyen] if r.get("due_date") or r.get("due_date_unreadable")]
    assert all(r.get("document_id") for r in [*kabul, *bekleyen])


# ── weak evidence is a refusal, with what the file has and what each readable kind needs ──────────────────────────────

def _csv(*satirlar: str) -> tuple[bytes, str]:
    return ("\n".join(satirlar) + "\n").encode("utf-8"), "x.csv"


def _refusal(veri: bytes, ad: str = "x.csv") -> str:
    t = tani(veri, ad)
    assert t.durum == TANINMADI, (t.durum, t.tur, t.ozet)
    return t.ozet


def test_an_invoice_list_with_a_service_column_is_not_a_cloud_bill():
    veri, ad = _csv("Cari,Hizmet,Vade,Tutar", "Acme,Danışmanlık,2026-12-01,5000")
    ozet = _refusal(veri, ad)
    assert ozet.startswith("Bu dosyanın türünü anlayamadım.")
    assert "Bulut" not in ozet and "service" not in ozet and "sunucu" not in ozet


def test_the_refusal_lists_the_headers_it_saw_and_what_each_kind_needs():
    veri, ad = _csv("Cari Unvan,Vade Tarihi,Tutar,Notlar", "Acme,2026-12-01,5000,x")
    ozet = _refusal(veri, ad)
    assert "Dosyada gördüğüm başlıklar: Cari Unvan, Vade Tarihi, Tutar, Notlar." in ozet
    assert "Banka ekstresi / hesap hareketleri: Tarih, Açıklama, Tutar (ya da Borç ve Alacak). Bu dosyada olmayan: Tarih, Açıklama." in ozet
    assert "Açık fatura / cari vade listesi: Cari (Unvan / Firma / Müşteri / Tedarikçi), Vade (Vade Tarihi), Fatura No" in ozet
    assert "Bu dosyada olmayan: Fatura No (Belge No / Evrak No), Tarih." in ozet
    assert "Mizan: Hesap Kodu" in ozet
    assert ozet.index("Banka ekstresi") < ozet.index("Açık fatura") < ozet.index("Mizan")


def test_a_file_with_no_known_header_names_what_it_has():
    veri, ad = _csv("foo,bar", "1,2")
    ozet = _refusal(veri, ad)
    assert "Dosyada gördüğüm başlıklar: foo, bar." in ozet and "Banka ekstresi" in ozet and "Mizan" in ozet


def test_the_refusal_never_names_a_kind_the_owner_never_heard_of():
    veri, ad = _csv("Ad Soyad,Unvan,Telefon", "Ali,Uzman,555")
    ozet = _refusal(veri, ad)
    for yabanci in ("Sprint", "KRI", "git log", "Personel listesi", "Bulut", "Kampanya", "headcount"):
        assert yabanci not in ozet


def test_two_open_item_sheets_are_not_guessed_between():
    wb = openpyxl.Workbook()
    for ad in ("Ocak", "Şubat"):
        ws = wb.create_sheet(ad)
        ws.append(["Cari", "Fatura No", "Tarih", "Vade", "Tutar", "Tür"])
        ws.append(["Acme", f"F-{ad}", "01.01.2026", "01.02.2026", 100, "Gelir"])
    del wb["Sheet"]
    buf = io.BytesIO()
    wb.save(buf)
    ozet = _refusal(buf.getvalue(), "iki.xlsx")
    assert "2 sayfa açık fatura listesi" in ozet and "'Ocak'" in ozet and "'Şubat'" in ozet


def test_a_plain_bank_statement_is_still_a_bank_statement():
    veri, ad = _csv("Tarih,Açıklama,Tutar", "01.01.2026,Kira,-5000")
    t = tani(veri, ad)
    assert (t.durum, t.tur) == (KESIN, S.BANKA_EKSTRESI)


def test_every_header_synonym_of_the_table_is_recognised_with_turkish_casing_and_trailing_blanks():
    from app.services.ingest.acik_kalem import roller

    basliklar = ["CARİ ÜNVAN ", " Vadesi", "FATURA NUMARASI", "Düzenleme Tarihi", "KALAN TUTAR", "Döviz Cinsi", "B-A"]
    assert roller(basliklar) == {"cari": 0, "vade": 1, "fatura no": 2, "tarih": 3, "kalan": 4, "para birimi": 5, "tür": 6}
    for sinonim, rol in (("Müşteri", "cari"), ("Tedarikçi", "cari"), ("Firma", "cari"), ("Unvan", "cari"), ("Evrak No", "fatura no"),
                         ("Belge No", "fatura no"), ("Vade", "vade"), ("Fatura Tarihi", "tarih"), ("PB", "para birimi"),
                         ("Borç Bakiye", "borç"), ("Alacak Bakiye", "alacak"), ("Tip", "tür"), ("Bakiye", "kalan")):
        assert roller([sinonim]) == {rol: 0}, sinonim


def test_an_invoice_register_with_vat_columns_is_not_an_open_item_list():
    """What was invoiced (net amount and VAT per rate) is not what is still open: refused, said in plain words."""
    veri, ad = _csv("Fatura No,Fatura Tarihi,Cari Ünvan,Matrah,KDV,Genel Toplam,Para Birimi,Vade Tarihi",
                    "F1,01.11.2026,Acme,1000,200,1200,TRY,01.12.2026")
    ozet = _refusal(veri, ad)
    assert "ön muhasebe" in ozet and "tutar" in ozet


def test_a_grand_total_column_alone_is_not_an_open_amount():
    veri, ad = _csv("Cari,Vade,Fatura No,Tarih,Genel Toplam", "Acme,01.12.2026,F1,01.11.2026,1200")
    assert tani(veri, ad).durum == TANINMADI
