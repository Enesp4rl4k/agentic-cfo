"""Table rows -> `app.parsers.acilis_satiri`: which rows of a statement table are a carried-over opening balance.

The rows are the folded-header dicts `rows._try_parse_csv` reads, BEFORE `satirlari_coz` rewrites their cells: an amount
and its balance are compared as written, with the one amount reader every other check uses.
"""
from __future__ import annotations

import re

from app.parsers.acilis_satiri import OPENING_REASON, devir_satirlari, tr_para
from app.parsers.direction import AMOUNT_COLUMNS, AMOUNT_VALUE_COLUMNS, BALANCE_ALIASES, norm_header
from app.services.ingest.dosya_sinyalleri import isaretli_kurus, tutar_coz
from app.services.ingest.hesap_gruplari import bolumler
from app.services.ingest.ozet_zincir import ozet_satirlari

_DATE_KEYS = ("date", "tarih", "islem tarihi")
_DESCRIPTION_KEYS = ("description", "aciklama", "detay")
_TARIH_GIBI = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")


def _amount(row: dict[str, str]) -> int | None:
    """The row's one amount in kuruş; None when it has none or two (debit AND credit): that is not an opening line."""
    found = [k for key, cell in row.items() if norm_header(key) in AMOUNT_COLUMNS and (k := tutar_coz(cell).kurus)]
    return found[0] if len(found) == 1 else None


def _first(row: dict[str, str], keys: tuple[str, ...]) -> str:
    return next((row[k] for k in keys if row.get(k)), "")


def devir_siniflari(
    rows: list[dict[str, str]], uncoded: list[int], notmoves: set[int],
) -> tuple[dict[int, str], set[int]]:
    """({opening row: why it is not a movement}, {rows that must be asked})."""
    descs = [_first(r, _DESCRIPTION_KEYS) or next((v for v in r.values() if v), "") for r in rows]
    amounts = [_amount(r) for r in rows]
    bals = [isaretli_kurus(next((v for k, v in r.items() if v and norm_header(k) in BALANCE_ALIASES), "")) for r in rows]
    dates = [_first(r, _DATE_KEYS) or None for r in rows]
    # One balance chain per (account, currency) when the file names its groups (hesap_gruplari); a carry-over starts ITS group's chain.
    parts = bolumler([rows[i] for i in uncoded])
    chains = [uncoded] if parts is None else [[uncoded[p] for p in part] for part in parts]
    opening: set[int] = set()
    ask: set[int] = set()
    for chain in chains:
        o, a = devir_satirlari(descs, amounts, bals, dates, chain, frozenset(notmoves))
        opening |= o
        ask |= a
    why = {i: OPENING_REASON.format(amount=tr_para(amounts[i] or 0)) for i in opening}
    # Page totals / carry lines the balance chain proves moved no money (ozet_zincir): skipped with their reason.
    totals: dict[int, str] = {}
    for chain in chains:
        totals |= ozet_satirlari(descs, amounts, bals, dates, chain, frozenset(notmoves) | frozenset(why))
    return {**totals, **why}, ask - opening - set(totals)


def metin_satiri(row: dict[str, str]) -> bool:
    """A line of the table with ONE cell of text and nothing else: "Sayfa 1 / 1", a legal note, the second line of a
    description that was not quoted. It carries no money, date or balance, so it is no movement: listed with the
    skipped lines, not held. A lone date or amount cell is not text (a row with only that is still held)."""
    dolu = [(k, v) for k, v in row.items() if v]
    if len(dolu) != 1:
        return False
    k, v = dolu[0]
    return norm_header(k) not in AMOUNT_VALUE_COLUMNS and tutar_coz(v).kurus is None and not _TARIH_GIBI.search(v)
