"""Önizleme ile devir/toplam sorusu birlikte: sorulan satır hiçbir toplama girmez ve bir kez sorulur."""
from __future__ import annotations

import pytest

from tests.test_ekstre_onizleme_tutarlilik import (  # noqa: F401 - _ortam is an autouse fixture
    _on,
    _ortam,
    ekstre,
)

BAKIYESIZ = [
    "01.12.2026;Devir Bakiyesi;100.000,00;",
    "02.12.2026;K-1;48.296,00;",
    "03.12.2026;K-2;;7.244,40",
    "04.12.2026;K-3;15.092,50;",
    "31.12.2026;Toplam Giriş;63.388,50;",
]


@pytest.mark.anyio
async def test_devir_ve_toplam_satiri_onizlemede_bekler_ve_bir_kez_sorulur() -> None:
    o = await _on(ekstre(BAKIYESIZ, basliklar="Tarih;Açıklama;Giriş;Çıkış"))
    s = o["sayilar"]
    assert (s["okunan"], s["kabul"], s["bekleyen"], s["hesap_sorusu"]) == (5, 3, 2, 0)
    sorulan = o["bekleyen"]["satirlar"]
    assert [r["aciklama"] for r in sorulan] == ["Devir Bakiyesi", "Toplam Giriş"]
    assert [r["nedenler"] for r in sorulan] == [["opening_or_deposit"], ["summary_suspect"]]
    assert o["dosya_toplamlari"] == [{
        "para": "TRY", "hareket": 3, "giris_kurus": 6_338_850, "cikis_kurus": 724_440, "toplanamayan": 0,
        "bekleyen": {"hareket": 2, "giris_kurus": 16_338_850, "cikis_kurus": 0, "toplanamayan": 0},
    }]
