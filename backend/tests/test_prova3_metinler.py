"""Third pilot rehearsal, text findings: an empty file says it is empty; a currency column that was read is not "kept as is"."""
from __future__ import annotations

import pytest

from app.api.veri_onizleme import _eslesme
from app.services.ingest.hazirla import hazirla
from app.services.ingest.recognize import DOSYA_BOS_METNI, KESIN, TANINMADI, tani


@pytest.mark.parametrize("veri", [b"", b"\n\n;;\n", b"\xef\xbb\xbf"])
def test_an_empty_file_says_it_is_empty(veri):
    sonuc = tani(veri, "bos.csv")
    assert sonuc.durum == TANINMADI
    assert sonuc.ozet == DOSYA_BOS_METNI and sonuc.ozet.startswith("Dosya boş")
    assert "anlayamadım" not in sonuc.ozet


def test_a_file_with_text_but_no_known_table_is_still_not_called_empty():
    sonuc = tani(b"Ad;Soyad\nAli;Veli\n", "x.csv")
    assert "Dosya boş" not in sonuc.ozet


def test_a_currency_column_that_was_read_is_not_listed_as_kept_as_it_is():
    csv = ("Tarih;Açıklama;Tutar;Para Birimi;Müşteri notu\n"
           "01.12.2026;Tahsilat;1.000,00;USD;a\n02.12.2026;Ödeme;-250,00;USD;b\n").encode()
    tanima = tani(csv, "ekstre.csv")
    assert tanima.durum == KESIN
    eslesme = _eslesme(hazirla(csv, "ekstre.csv", tanima))
    assert eslesme["para_sutunu"] is True
    assert "Para Birimi" not in eslesme["tutulan"]
    assert "Müşteri notu" in eslesme["tutulan"]          # a column nobody reads is still said so
