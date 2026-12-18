"""A carried-over opening balance is not a movement.

Some banks print the balance carried into the period as a row of its own and write it in the Borç / Alacak (or
Tutar) column as well as in the balance column: "01.12  Açılış Bakiyesi  41.240,00  41.240,00". The balance chain
reconciles around such a row (the first row has no row before it to be checked against), so reading it as a
deposit or a payment is silently wrong by exactly the opening balance. This module says which rows are that:

  opening  the row names a carry-over ("Devir", "Devreden Bakiye", "Açılış Bakiyesi", "Önceki dönem devri" ...)
           and its amount equals its own resulting balance (past the first row: and the balance before it):
           it SETS the balance, it moves nothing. It is listed among the non-movement lines with its reason.
  ask      the row cannot be told apart from a real first movement: it is the first row of the chain (no balance
           before it), its amount equals its own resulting balance, and either nothing in the description says
           "carry-over" or the carry-over wording does not agree with the numbers (wrong by a cent). Nothing is
           guessed: the row waits for one plain question and counts for nothing until it is answered.

Pure functions, no I/O. `norm_header` / `date_orders` are the ones the direction code reads the file with.
"""
from __future__ import annotations

from app.parsers.balance_chain import date_orders
from app.parsers.direction import norm_header

# A carry-over, named as a whole phrase: "Devreden KDV" and "Devir fatura ödemesi" are transactions, never a prefix match.
CARRY_PHRASES = frozenset({
    "devir", "devreden", "devir bakiye", "devir bakiyesi", "devreden bakiye", "devreden bakiyesi",
    "acilis", "acilis bakiye", "acilis bakiyesi", "donem basi bakiye", "donem basi bakiyesi", "donem basi devir",
    "onceki donem devri", "onceki donem devir", "onceki donemden devir", "onceki donem devir bakiyesi",
    "onceki donem bakiyesi", "gecen donem devri", "gecen donemden devir", "gecen donem devir bakiyesi",
    "onceki bakiye", "bakiye devri", "onceki donemden devreden", "onceki donemden devreden bakiye",
    "opening balance", "opening", "balance forward", "brought forward", "balance brought forward",
    "previous balance",
})

# {amount}: the row's own amount, written the Turkish way. Said to the person beside the skipped line.
OPENING_REASON = "tutarı ({amount}) kendi bakiyesine eşit; dönem başı devir bakiyesi olarak okundu, hareket sayılmadı"

def names_carry_over(description: str) -> bool:
    """The WHOLE description is a carry-over phrase (a trailing amount, "Devir Bakiye: 41.240,00", does not matter)."""
    if len(description) > 200:
        return False
    words = norm_header(description).split()
    while words and words[-1].isdigit():
        words.pop()
    return " ".join(words) in CARRY_PHRASES


def _walk(
    chain: list[int], descs: list[str], amounts: list[int | None], bals: list[int | None], already: frozenset[int],
) -> tuple[set[int], set[int]]:
    """One pass over the rows in the order the money moved (oldest first)."""
    opening: set[int] = set()
    ask: set[int] = set()
    before: int | None = None     # the balance of the last row that has one
    for i in chain:
        amount, balance = amounts[i], bals[i]
        if i not in already and amount and balance is not None:
            same = abs(balance) == amount
            carry = names_carry_over(descs[i])
            if before is None:
                if carry and same:
                    opening.add(i)
                elif carry or same:
                    ask.add(i)
            elif carry and same and balance == before:
                opening.add(i)
        if balance is not None:
            before = balance
    return opening, ask


def devir_satirlari(
    descs: list[str], amounts: list[int | None], bals: list[int | None], dates: list[str | None],
    rows: list[int], already: frozenset[int] = frozenset(),
) -> tuple[set[int], set[int]]:
    """(opening, ask): indexes of the rows that are a carry-over, and of those that must be asked.

    `rows` are the statement's own rows in file order (no account-coded ledger rows); `already` are those known not to be
    movements: their balance starts the chain but they are never classified here. `amounts` are magnitudes in kuruş
    (None or 0: no amount), `bals` signed kuruş. The row order comes from the dates when they decide it (a newest-first
    file starts at its LAST row); when they do not, both ends are looked at."""
    if not rows:
        return set(), set()
    orders = date_orders([dates[i] for i in rows])
    walks = [rows[::-1]] if orders == (True,) else [rows] if orders == (False,) else [rows, rows[::-1]]
    opening: set[int] = set()
    ask: set[int] = set()
    for chain in walks:
        o, a = _walk(chain, descs, amounts, bals, already)
        opening |= o
        ask |= a
    return opening, ask - opening


def tr_para(kurus: int) -> str:
    """4124000 -> "41.240,00" (Turkish writing, no symbol)."""
    lira, rest = divmod(abs(kurus), 100)
    return f"{'-' if kurus < 0 else ''}{lira:,}".replace(",", ".") + f",{rest:02d}"
