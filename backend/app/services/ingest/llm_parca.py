"""Belge metni modele PARÇA PARÇA verilir; okunmayan kısım hiçbir zaman sessizce düşmez.

Özel ayrıştırıcısı olmayan bir bankanın PDF ekstresi modele giderken eskiden ilk 8000 karakterde kesiliyordu: kesilen yerden
sonraki hareketler yok oluyor, kullanıcı tamammış gibi görünen bir ekstre görüyordu. Şimdi metin satır sınırlarından parçalanır
(her parça ayrı okunur); parça sayısı `MAKS_PARCA` ile sınırlıdır (model maliyeti). Sınırın ötesinde kalan kısım ve model
cevap vermediği halde hareket gibi satırlar içeren parça, yüklemenin sonucunda "okunamayan bölüm" olarak (tutulmuş uyarıyla)
söylenir; bakiye kanıtı bu satırlara dayanarak tam sayılmaz.
"""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

PARCA_UZUNLUGU = 8000
MAKS_PARCA = 6
_HAREKET_GIBI = re.compile(r"(?<!\d)\d{1,2}[./]\d{1,2}[./]\d{4}(?!\d).*\d")   # a date and, after it, a figure


def parcala(metin: str, uzunluk: int = PARCA_UZUNLUGU) -> list[str]:
    """The text in pieces of at most `uzunluk` characters, cut at line ends (a single longer line is cut where it must be);
    joined again they give the text back: nothing is dropped."""
    parcalar: list[str] = []
    mevcut = ""
    for satir in metin.splitlines(keepends=True):
        while len(satir) > uzunluk:
            if mevcut:
                parcalar.append(mevcut)
                mevcut = ""
            parcalar.append(satir[:uzunluk])
            satir = satir[uzunluk:]
        if len(mevcut) + len(satir) > uzunluk and mevcut:
            parcalar.append(mevcut)
            mevcut = ""
        mevcut += satir
    if mevcut:
        parcalar.append(mevcut)
    return parcalar


def _uyari(no: int, tr: str, en: str) -> dict[str, Any]:
    return {"page": no, "state": "hold", "tr": tr, "en": en}


async def parca_parca_oku(
    metin: str, cikar: Callable[[str, Any], Awaitable[list[dict[str, Any]]]], settings: Any,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(rows, warnings): every part of the text read by `cikar`; the warnings (page-gap entry shape, state "hold") say
    what was NOT read: the parts over the limit (with the share read) and a part with dated amounts the model gave no row for."""
    parcalar = parcala(metin)
    okunan, kalan = parcalar[:MAKS_PARCA], parcalar[MAKS_PARCA:]
    satirlar: list[dict[str, Any]] = []
    uyarilar: list[dict[str, Any]] = []
    for n, parca in enumerate(okunan, 1):
        cikan = await cikar(parca, settings)
        satirlar.extend(cikan)
        if not cikan and len(parcalar) > 1 and _HAREKET_GIBI.search(parca):
            uyarilar.append(_uyari(
                n, f"Belgenin {n}. bölümünden hareket okunamadı; bu bölümdeki işlemler eksik olabilir",
                f"No transactions could be read from part {n} of the document; its movements may be missing",
            ))
    if kalan:
        okunan_oran = 100 * sum(len(p) for p in okunan) // max(len(metin), 1)
        uyarilar.append(_uyari(
            MAKS_PARCA + 1,
            f"Belgenin yalnızca ilk %{okunan_oran}'si okundu ({len(kalan)} bölüm okunmadı); kalan kısımdaki işlemler eksik, "
            "ekstre tam okunmadı ve bakiye kanıtı tam sayılmaz",
            f"Only the first {okunan_oran}% of the document was read ({len(kalan)} parts not read); the transactions in the rest "
            "are missing, the statement was not fully read and the balance proof is not complete",
        ))
    return satirlar, uyarilar


def kismi_okumayi_belirt(sonuc: Any, uyarilar: list[dict[str, Any]], dosya: str) -> Any:
    """Put the warnings on the result where the upload screen reads them (`pages_not_read`) and hold the run: never a silent cut."""
    if not uyarilar or not sonuc.ok:
        return sonuc
    ad = Path(dosya).name
    eski = list((sonuc.patch or {}).get("pages_not_read") or [])
    sonuc.patch = {**(sonuc.patch or {}), "pages_not_read": [*eski, {"file": ad, "pages": uyarilar}]}
    sonuc.detail = f"[Okunamayan bölümler / Parts not read: {'; '.join(u['tr'] for u in uyarilar)}] {sonuc.detail}"
    sonuc.needs_review = True
    return sonuc
