"""Pilot re-audit Y7, Y9, Y10: the address of a new company is ASCII, a refused file is not listed as an analysis,
and the column check names the columns the way a person does."""
from __future__ import annotations

import pytest

from app.services.csv_validator import CSVValidator
from app.services.org_provisioning import ascii_fold, slugify


@pytest.mark.parametrize("name,slug", [
    ("Kaya Mensucat AŞ", "kaya-mensucat-as"),
    ("Çağrı Güneş Öğütme Ürünleri", "cagri-gunes-ogutme-urunleri"),
    ("IŞIK İnşaat", "isik-insaat"),
    ("ığüöçş ĞÜÖÇŞ", "iguocs-guocs"),
    ("Café & Co.", "cafe-co"),
    ("   ", ""),
])
def test_slugs_are_ascii(name: str, slug: str) -> None:
    assert slugify(name) == slug
    assert slugify(name).isascii()


def test_ascii_fold_keeps_the_letters_a_person_would() -> None:
    assert ascii_fold("Şişli İstanbul") == "Sisli Istanbul"


def test_missing_required_columns_are_named_in_turkish_with_the_headers_found() -> None:
    result = CSVValidator.validate("Ad;Soyad;Şehir\nAli;Yılmaz;İzmir\n".encode(), "x.csv")
    messages = [i.message for i in result.row_issues if i.code == "MISSING_REQUIRED_COLUMN"]
    assert len(messages) == 2
    assert messages[0].startswith("Zorunlu sütun bulunamadı: Tarih.")
    assert messages[1].startswith("Zorunlu sütun bulunamadı: Tutar.")
    for m in messages:
        assert "Ad, Soyad, Şehir" in m
        assert "'date'" not in m and "'amount'" not in m
