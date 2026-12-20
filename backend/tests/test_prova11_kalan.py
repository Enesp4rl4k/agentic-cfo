"""Prova 11, kalan bulgular (9): a table that looks like none of the supported kinds gets a short refusal.

A table that nearly fits one kind keeps the long form (what it has, what is missing: that is what lets a person fix it).
"""

from __future__ import annotations

from app.services.ingest.recognize import TANINMADI
from tests.test_ingest import tani


def _csv(*satirlar: str) -> tuple[bytes, str]:
    return ("\n".join(satirlar) + "\n").encode("utf-8"), "dosya.csv"


def test_a_table_of_another_kind_is_refused_in_a_few_lines_that_still_name_what_to_write():
    veri, ad = _csv("Ad,Soyad,E-posta,Telefon", "Ayşe,Demir,a@example.com,0555")
    t = tani(veri, ad)
    assert t.durum == TANINMADI
    assert len(t.ozet) < 700
    assert "Dosyada gördüğüm başlıklar: Ad, Soyad, E-posta, Telefon." in t.ozet
    for isim in ("Banka ekstresi", "Açık fatura / cari vade listesi", "Mizan", "Hesap Kodu", "Excel"):
        assert isim in t.ozet
    assert "Bu dosyada olmayan" not in t.ozet and "Okunmadı" not in t.ozet


def test_a_table_that_nearly_fits_a_kind_still_says_what_is_missing():
    veri, ad = _csv("Cari Unvan,Vade Tarihi,Tutar,Notlar", "Acme,2026-12-01,5000,x")
    t = tani(veri, ad)
    assert t.durum == TANINMADI
    assert "Bu dosyada olmayan: Fatura No (Belge No / Evrak No), Tarih." in t.ozet
