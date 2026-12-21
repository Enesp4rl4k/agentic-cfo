"""One statement file, several accounts: each (account, currency) keeps its OWN running-balance chain.

A balance is a fact about one account in one currency. A file that stacks a TL account and a USD account (or interleaves
their rows by date) has one "Bakiye" column, but its step from a TL row to a USD row is not a movement of anything: chained
across the switch it either holds the first row after it, or (interleaved) every row of the file. Here the rows are split by what
the FILE ITSELF says about them: a currency column, an IBAN / account-number column, or a title line between the blocks
that names one ("Para Birimi: USD", an IBAN). Order inside a group stays the file order.

Nothing is inferred. A file whose money rows cannot all be placed in a group (no currency or account column, no block title,
or a column filled only for some rows) is NOT split: it is read as one chain, exactly as before, and holds and asks when
that chain does not reconcile. A group that cannot be settled on its own sends the whole file back to that one-chain reading,
so the question the person answers still covers the whole file.
"""
from __future__ import annotations

import re
from typing import Any

from app.core.turkish import fold
from app.parsers.balance_chain import row_currency
from app.parsers.direction import AMOUNT_VALUE_COLUMNS, FileDirection, norm_header, resolve_file
from app.parsers.hesap_kimligi import iban_in
from app.services.ingest.dosya_sinyalleri import (
    HUCRE_PARA_SUTUNU,
    metindeki_para,
    para_jetonsuz,
    tutar_coz,
)

# Folded, normalised header words (`norm_header`) of a column that names the account a row belongs to.
HESAP_SUTUNLARI = frozenset({
    "iban", "iban no", "hesap iban", "hesap no", "hesap numarasi", "hesap numara", "hesap", "account", "account no",
    "account number", "account iban",
})

Key = tuple[str, str]   # (currency, account); "" where the file says nothing about that half


def _hesap(row: dict[str, str]) -> str:
    """The account a row names in its own account column ("" when it names none)."""
    for k, v in row.items():
        if v and norm_header(k) in HESAP_SUTUNLARI:
            return re.sub(r"\s", "", str(v)).upper()
    return ""


def _parali(row: dict[str, str]) -> bool:
    """The row holds a readable amount or balance."""
    return any(v and norm_header(k) in AMOUNT_VALUE_COLUMNS and tutar_coz(v).kurus is not None for k, v in row.items())


# Para birimini TÜRKÇE SÖZCÜKLE adlandıran blok başlığı ("Dolar Hesabı", "Türk Lirası Hesabı", "ABD Doları"). Sıkı: satırın TÜMÜ bu
# sözlükten çıkmalı (para sözcüğü + hesap/vade türü sözcükleri, en az iki sözcük); bir açıklama ("Dolar alımı", "Euro Hesabı'na virman") başlık sayılmaz.
_PARA_SOZCUKLERI = {
    "dolar": "USD", "dolari": "USD", "dollar": "USD", "euro": "EUR", "avro": "EUR", "sterlin": "GBP", "pound": "GBP",
    "lira": "TRY", "lirasi": "TRY",
}
_BASLIK_DOLGUSU = frozenset({
    "hesap", "hesabi", "vadesiz", "vadeli", "mevduat", "doviz", "para", "birimi", "cinsi", "turu", "abd", "amerikan", "turk",
    "ingiliz", "ve", "ozel", "bireysel", "ticari", "cari",
})


def _sozcukle_para(text: str) -> set[str]:
    """Başlık satırının Türkçe sözcüklerle adlandırdığı para birimleri (ISO kodu); satır başlık sözlüğünün dışına çıkıyorsa boş."""
    sozcukler = re.findall(r"[^\W_]+", fold(para_jetonsuz(text)))
    if len(sozcukler) < 2 or any(w not in _PARA_SOZCUKLERI and w not in _BASLIK_DOLGUSU for w in sozcukler):
        return set()
    return {_PARA_SOZCUKLERI[w] for w in sozcukler if w in _PARA_SOZCUKLERI}


def metin_basligi(text: str) -> Key | bool | None:
    """What a line of text names as the account of the rows below it: a (currency, IBAN) key; None when it names nothing (a page
    note: the block goes on); False when it names several currencies (the blocks can no longer be told apart)."""
    codes = metindeki_para(text)
    if not codes and not iban_in(text):
        codes = _sozcukle_para(text)
    if len(codes) > 1:
        return False
    iban = iban_in(text)
    return (next(iter(codes), ""), iban) if codes or iban else None


def _blok_basligi(row: dict[str, str]) -> Key | bool | None:
    """The title a row of ONE text cell and nothing else is (`metin_satiri`), else None."""
    from app.services.ingest.devir import metin_satiri

    return metin_basligi(next(v for v in row.values() if v)) if metin_satiri(row) else None


def satir_anahtarlari(rows: list[dict[str, str]]) -> list[Key | None]:
    """The (currency, account) each row belongs to by its own cells, else by the title line above it; None when it has none."""
    block: Key | None = None
    keys: list[Key | None] = []
    for row in rows:
        title = _blok_basligi(row)
        if title is False:
            block = None
        elif isinstance(title, tuple):
            block = title
        currency = row_currency(row) or (block[0] if block else "")
        account = _hesap(row) or (block[1] if block else "")
        keys.append((currency, account) if currency or account else None)
    return keys


def bolumler(rows: list[dict[str, str]]) -> list[list[int]] | None:
    """The row positions of each (account, currency) in file order; None when the file is one chain as far as it says
    (fewer than two groups) or when a money row cannot be placed in any group."""
    keys = satir_anahtarlari(rows)
    money = [i for i, r in enumerate(rows) if _parali(r)]
    if any(keys[i] is None for i in money):
        return None
    order = list(dict.fromkeys(keys[i] for i in money))
    if len(order) < 2:
        return None
    groups: dict[Key | None, list[int]] = {k: [] for k in order}
    last = order[0]
    for i, k in enumerate(keys):
        last = k if k in groups else last        # a line without a key (a page note, a blank) stays with the block above it
        groups[last].append(i)
    return list(groups.values())


def cozumle(
    headers: list[str], rows: list[dict[str, str]], skip: frozenset[int] = frozenset(), identity: str = "",
    labels: dict[str, str] | None = None,
) -> FileDirection:
    """`direction.resolve_file`, once per (account, currency) group when the file names its groups; the rows' results are
    put back in file order. Any group that waits for a question sends the whole file back to one reading (see the module doc)."""
    parts = bolumler(rows)
    if parts is None:
        return resolve_file(headers, rows, skip, identity, labels)
    # A block title that names the currency IS the file's own statement of it for the rows below: a row with no currency of its own
    # takes it (as a currency written in its amount cell would; hidden from the stored text).
    for key, row in zip(satir_anahtarlari(rows), rows, strict=True):
        if key and key[0] and not row_currency(row) and _parali(row):
            row[HUCRE_PARA_SUTUNU] = key[0]
    placed: list[Any] = [None] * len(rows)
    results: list[FileDirection] = []
    for part in parts:
        sub = resolve_file(
            headers, [rows[i] for i in part], frozenset(p for p, i in enumerate(part) if i in skip), identity, labels,
        )
        if sub.hold is not None:
            return resolve_file(headers, rows, skip, identity, labels)
        for i, direction in zip(part, sub.rows, strict=True):
            placed[i] = direction
        results.append(sub)
    notes = list(dict.fromkeys(n for r in results for n in r.notes))
    sources = [r.chain_source for r in results]
    # A remembered-answer source is claimed only when EVERY group's chain proved the convention.
    return FileDirection(placed, notes, None, sources[0] if all(sources) else None)
