"""Tek bozuk satırlı sentetik banka dosyaları (KURGUSAL): 7 iyi hareket, ortada TEK bozuk satır.

Test (`test_ekstre_tek_bozuk_satir`) ve xls fixture üreteci (`fixtures/ekstre_tek_bozuk/uret.py`) aynı satırları kullanır.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from tests import banka_dosya_ornek as O

HAREKETLER: list[tuple[str, str, Decimal]] = [
    ("03.02.2026", "HAVALE GELEN ÖZTÜRK İŞ ORTAKLIĞI", Decimal("12500.00")),
    ("04.02.2026", "KİRA ÖDEMESİ ŞUBAT", Decimal("-7500.00")),
    ("05.02.2026", "POS TAHSİLATI", Decimal("3480.50")),
    ("06.02.2026", "FATURA ÖDEMESİ", Decimal("-1234.56")),
    ("09.02.2026", "EFT GİDEN", Decimal("-250.00")),
    ("10.02.2026", "MAAŞ ÖDEMESİ", Decimal("-4200.00")),
    ("11.02.2026", "SATIŞ TAHSİLATI", Decimal("6100.25")),
]
ACILIS = Decimal("10000.00")
KAPANIS = ACILIS + sum((t for _, _, t in HAREKETLER), Decimal(0))
TURLER = ("tarih", "tutar", "kayik", "bos_satir", "altbilgi_not", "altbilgi_toplam")
EKLE_SIRA = 2          # bozuk satır, ikinci iyi satırdan sonra gelir (ortada)
BASLIK = {
    "borc_alacak": ["İşlem Tarihi", "Açıklama", "Borç", "Alacak", "Bakiye"],
    "isaretli": ["Tarih", "İşlem Açıklaması", "İşlem Tutarı", "Bakiye"],
    "gosterge": ["Tarih", "Açıklama", "Tutar", "B/A", "Bakiye"],
}
# bozuk satırın tutar hücresinin sütunu
_TUTAR_SUTUNU = {"borc_alacak": 3, "isaretli": 2, "gosterge": 2}


def _hucreler(duzen: str, tarih: str, aciklama: str, tutar: Decimal, bakiye: str) -> list[Any]:
    """Bir hareket satırının hücreleri (tutar işaretli: eksi = para çıkışı)."""
    if duzen == "borc_alacak":
        return [tarih, aciklama, O.tr(-tutar) if tutar < 0 else "", O.tr(tutar) if tutar > 0 else "", bakiye]
    if duzen == "isaretli":
        return [tarih, aciklama, O.tr(tutar), bakiye]
    return [tarih, aciklama, O.tr(abs(tutar)), "B" if tutar < 0 else "A", bakiye]


def bozuk_satir(duzen: str, tur: str, bakiye_modu: str) -> list[Any]:
    """TEK bozuk satır: kurulu zincire girmeyen, 10,00 tutarlı bir alacak; `tur` neyinin bozuk olduğunu söyler."""
    bakiye = "10.000,00" if bakiye_modu == "uyumsuz" else ""
    satir = _hucreler(duzen, "04.02.2026", "BOZUK SATIR", Decimal("10.00"), bakiye)
    if tur == "tarih":
        satir[0] = "31.02.2026"
    elif tur == "tutar":
        satir[_TUTAR_SUTUNU[duzen]] = "1O,00"
    elif tur == "kayik":
        satir = [satir[0], "", *satir[1:]]
    elif tur == "bos_satir":
        satir = []
    elif tur == "altbilgi_not":
        satir = ["28.02.2026", "Sayfa 1 / 2 - yazdırma tarihi", *[""] * (len(BASLIK[duzen]) - 2)]
    elif tur == "altbilgi_toplam":
        satir = ["TOPLAM", "", O.tr(Decimal("12345.67")), *[""] * (len(BASLIK[duzen]) - 3)]
    return satir


def dosya_satirlari(duzen: str, tur: str | None = None, bakiye_modu: str = "uyumsuz") -> list[list[Any]]:
    """Üst bilgi, başlık, 7 iyi hareket (ve istenirse TEK bozuk satır), altbilgi. Kapanış bakiyesi iyi satırlarındır."""
    rows: list[list[Any]] = [
        ["Hesap Sahibi: ÖRNEK TİCARET LTD. ŞTİ."], [f"IBAN: {O.HESAP}"], ["Hesap Para Birimi: TRY"],
        ["Dönem: 01.02.2026 - 28.02.2026"], [f"Açılış Bakiyesi: {O.tr(ACILIS)}"], [], BASLIK[duzen],
    ]
    bakiye = ACILIS
    for i, (tarih, ad, tutar) in enumerate(HAREKETLER):
        if tur is not None and i == EKLE_SIRA:
            rows.append(bozuk_satir(duzen, tur, bakiye_modu))
        bakiye += tutar
        rows.append(_hucreler(duzen, tarih, ad, tutar, O.tr(bakiye)))
    rows += [["TOPLAM"], [f"Kapanış Bakiyesi: {O.tr(KAPANIS)}"]]
    return rows


def satir_numarasi(rows: list[list[Any]]) -> int:
    """Bozuk satırın dosyadaki 1 tabanlı satır numarası: başlığın altındaki EKLE_SIRA'ıncı hareketin yeri."""
    baslik = next(i for i, r in enumerate(rows) if r and r[0] in ("İşlem Tarihi", "Tarih"))
    return baslik + 1 + EKLE_SIRA + 1
