"""Where a statement's balance chain breaks, said once for the whole file (prova 8, finding 5).

A text statement whose running balances do not chain is held whole: the directions cannot be read off the balance, so every
row of it waits, the sound ones too (that caution is right). Seven rows all saying "yön belirsiz" tell nobody which balance is
wrong. This names the first row whose balance does not follow from the row above it: "Bakiye zinciri <satır>de tutmuyor;
bu dosyanın satırları bu yüzden bekliyor." Nothing is released or changed by it; it only says why the file waits.
"""
from __future__ import annotations

from itertools import pairwise
from typing import Any

GENERIC = "Tutarların yönünü gösteren bir sütun ya da işaret bulunamadı."
# The note of a row at the END of a balance chain (nothing on one side to compare its balance with): its direction cannot be read.
CHAIN_END_NOTE = "bakiye zincirinin ucu: yön okunamadı"
SENTENCE = "Bakiye zinciri {where} satırında tutmuyor; bu dosyanın satırları bu yüzden bekliyor."


def _day(value: Any) -> str:
    text = str(value or "")[:10]
    return f"{text[8:10]}.{text[5:7]}.{text[:4]}" if len(text) == 10 and text[4] == "-" else text


def first_break(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """{"index", "date", "description"} of the first row whose balance is not the row above's plus or minus its amount.

    The file order the chain follows best (oldest first or newest first) is the one read; None when fewer than two rows
    carry a balance and an amount, or when every step holds (then something else is wrong with the file, not a link)."""
    best: tuple[int, int] | None = None   # (steps that hold, first failing row index) of the better order
    for newest_first in (False, True):
        order = list(range(len(rows) - 1, -1, -1)) if newest_first else list(range(len(rows)))
        hits, failing = 0, None
        for before, now in pairwise(order):
            a, b, amount = rows[before].get("balance_cents"), rows[now].get("balance_cents"), rows[now].get("amount_cents")
            if a is None or b is None or amount is None:
                continue
            if amount and abs(b - a) == amount:
                hits += 1
            elif failing is None:
                failing = now
        if failing is not None and (best is None or hits > best[0]):
            best = (hits, failing)
    if best is None:
        return None
    row = rows[best[1]]
    return {"index": best[1], "date": str(row.get("transaction_date") or "")[:10], "description": str(row.get("description") or "")[:80]}


def no_signal(rows: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    """(the note of the file's question, extra fields of it): the break named when the balances show one."""
    broke = first_break(rows)
    if broke is None:
        return GENERIC, None
    where = f"{_day(broke['date'])} tarihli “{broke['description']}”".strip() if broke["description"] else _day(broke["date"])
    return SENTENCE.format(where=where), {"chain_break": broke}


def mark_chain_ends(rows: list[dict[str, Any]]) -> None:
    """Text-read rows whose directions came off the balance (`direction_from_balance`): the first and last row left without a
    direction are the ends of the chain, not wrong rows. They are marked (`chain_end`) so the person is told why, in plain words."""
    if not any(r.get("direction_from_balance") for r in rows):
        return
    for r in (rows[0], rows[-1]) if rows else ():
        if r.get("type") is None and r.get("amount_cents") and not (r.get("balance_mismatch") or r.get("outside_chain")):
            r["chain_end"] = True
