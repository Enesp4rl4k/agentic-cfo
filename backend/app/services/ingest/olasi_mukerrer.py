"""Olası mükerrer: aynı gün, aynı tutar, aynı yön, FARKLI açıklama. Yalnız işaretlenir; hiçbir satır kendiliğinden atlanmaz.

Birebir mükerrer (aynı kimlik: gün + tutar + yön + açıklama) önizlemenin `tekrar` sayısında zaten sayılır ve yazarken
kayıtlı satırla birleşir. Olası mükerrer ondan ayrı bir sorudur: iki satır aynı parayı aynı gün aynı yönde hareket
ettiriyor ama açıklamaları (ya da referansları) farklı, yani aynı işlem iki farklı yazılmış da olabilir, aynı gün iki
ayrı ödeme de olabilir. Bunu bilen kişidir; sistem yalnız sorar: satıra `olasi_mukerrer` işareti ve sayısı konur.

İki yerde bakılır: aynı dosyanın içinde (`dosya`) ve şirketin kayıtlı defterinde (`kayit`). Aynı açıklamalı iki satır
(dosyada art arda iki aynı kira ödemesi) olası mükerrer SAYILMAZ: o, birebir kimliğin işidir.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import same_currency
from app.core.turkish import fold
from app.models.canonical_transaction import CanonicalTransaction, money_rows
from app.services.ledger_documents import EXCLUDED, day_of

_MAX_ACIKLAMA = 200      # a description is never read past this (uploaded text)
_PARCA = 400             # amounts per ledger query

Anahtar = tuple[str, int, str]


def aciklama_anahtari(metin: Any) -> str:
    """The description as compared: folded, punctuation and spacing removed ("Kira Ödemesi." == "KIRA ODEMESI")."""
    return re.sub(r"[^a-z0-9]+", " ", fold(str(metin or "")[:_MAX_ACIKLAMA])).strip()


def satir_anahtari(row: dict[str, Any]) -> Anahtar | None:
    """(gün, tutar kuruş, yön) of a row; None when it lacks one of them (a row nobody could place is nobody's duplicate)."""
    gun, tutar, yon = str(row.get("transaction_date") or "")[:10], row.get("amount_cents"), row.get("type")
    if not gun or not tutar or yon not in ("income", "expense"):
        return None
    return gun, int(tutar), str(yon)


def dosya_icinde(rows: list[dict[str, Any]]) -> set[int]:
    """Indexes of rows that share (gün, tutar, yön, para birimi) with another row of the file whose description differs."""
    gruplar: dict[tuple[Anahtar, str], list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if (k := satir_anahtari(r)) is not None:
            gruplar[(k, str(r.get("currency") or "").upper())].append(i)
    isaretli: set[int] = set()
    for uyeler in gruplar.values():
        if len({aciklama_anahtari(rows[i].get("description")) for i in uyeler}) > 1:
            isaretli.update(uyeler)
    return isaretli


async def kayitta(db: AsyncSession | None, org_id: str | None, rows: list[dict[str, Any]]) -> set[int]:
    """Indexes of rows for which the company's ledger holds a row of the same (gün, tutar, yön, para birimi) and a DIFFERENT
    description; a row that also has a ledger row with its own description is the exact-duplicate case and is not flagged."""
    anahtarli = [(i, k) for i, r in enumerate(rows) if (k := satir_anahtari(r)) is not None]
    if db is None or not org_id or not anahtarli:
        return set()
    gunler = sorted({k[0] for _, k in anahtarli})
    tutarlar = sorted({k[1] for _, k in anahtarli})
    kayitli: dict[Anahtar, list[tuple[str, str]]] = defaultdict(list)
    for i in range(0, len(tutarlar), _PARCA):
        sonuc = await db.execute(
            select(
                CanonicalTransaction.transaction_date, CanonicalTransaction.amount_cents, CanonicalTransaction.direction,
                CanonicalTransaction.currency, CanonicalTransaction.description,
            ).where(
                CanonicalTransaction.org_id == org_id,
                CanonicalTransaction.ledger_status != EXCLUDED,
                money_rows(),
                CanonicalTransaction.amount_cents.in_(tutarlar[i:i + _PARCA]),
                CanonicalTransaction.transaction_date >= datetime.combine(datetime.fromisoformat(gunler[0]).date(), time.min, UTC),
                CanonicalTransaction.transaction_date <= datetime.combine(datetime.fromisoformat(gunler[-1]).date(), time.max, UTC),
            )
        )
        for r in sonuc:
            kayitli[(day_of(r.transaction_date).isoformat(), r.amount_cents, r.direction)].append(
                (str(r.currency or ""), aciklama_anahtari(r.description)))
    isaretli: set[int] = set()
    for i, k in anahtarli:
        benzer = [(para, ad) for para, ad in kayitli.get(k, []) if same_currency(rows[i].get("currency"), para)]
        kendi = aciklama_anahtari(rows[i].get("description"))
        if benzer and all(ad != kendi for _, ad in benzer):
            isaretli.add(i)
    return isaretli


async def olasi_mukerrerler(
    db: AsyncSession | None, org_id: str | None, rows: list[dict[str, Any]],
) -> dict[int, str]:
    """index -> where the possible duplicate is: "dosya" (another row of this file) or "kayit" (the company's ledger)."""
    icerde = dosya_icinde(rows)
    defterde = await kayitta(db, org_id, rows)
    return {i: "dosya" if i in icerde else "kayit" for i in sorted(icerde | defterde)}
