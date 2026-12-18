"""Pilot rehearsal 6, finding 5: what an upload that cannot be read says, and which PDFs are financial documents."""
from __future__ import annotations

import io

import pytest

from app.services.ingest.recognize import tani
from app.services.sheet_isolation import SheetOkunamadi, read_sheets


def _pdf(lines: list[str]) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((50, 60 + 16 * i), line)
    out = io.BytesIO()
    out.write(doc.tobytes())
    return out.getvalue()


def test_text_under_an_xlsx_name_gets_one_turkish_sentence():
    with pytest.raises(SheetOkunamadi) as caught:
        read_sheets(b"Tarih;Aciklama;Tutar\n01.03.2026;Kira;100,00\n", "xlsx")
    assert str(caught.value) == "Dosyanın adı .xlsx ile bitiyor ama içeriği bir Excel dosyası değil."
    assert "\n" not in caught.value.user_text and "content" not in caught.value.user_text


def test_a_damaged_workbook_is_said_in_turkish_only():
    with pytest.raises(SheetOkunamadi) as caught:
        read_sheets(b"PK\x03\x04 not really", "xlsx")
    assert not any(w in caught.value.user_text for w in ("could not", "workbook", "password"))


def test_a_recipe_pdf_is_not_a_financial_document():
    t = tani(_pdf(["Elmali kek tarifi", "2 yumurta, 1 su bardagi seker", "180 derecede 35 dakika pisirin"]), "tarif.pdf")
    assert t.durum == "taninmadi" and t.okunamaz
    assert t.ozet == "Bu PDF'te okunabilen bir ekstre tablosu ya da satır yok; finansal belge olarak kabul edilmedi."


def test_a_statement_pdf_is_still_a_financial_document():
    t = tani(_pdf(["HESAP EKSTRESI", "Tarih Aciklama Tutar Bakiye", "01.03.2026 KIRA ODEMESI -5.000,00 95.000,00",
                   "02.03.2026 SATIS TAHSILAT 1.200,50 96.200,50"]), "ekstre.pdf")
    assert t.durum == "kesin" and t.tur


def test_an_invoice_pdf_without_dates_in_rows_is_still_accepted():
    t = tani(_pdf(["FATURA", "Fatura No: ABC2026000001", "Mal Hizmet Toplam Tutari 1.000,00", "KDV 200,00",
                   "Odenecek Tutar 1.200,00"]), "fatura.pdf")
    assert t.durum == "kesin"
