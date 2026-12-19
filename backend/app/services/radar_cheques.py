"""Cheques and notes a person entered, in the cash route: shown in their due week, never in today's balance.

A cheque the owner enters is the owner's statement, not money the bank proved. So it is not in the starting balance,
it is placed in its due week, and wherever the route's headline depends on a received cheque being collected the text
says so ("çek tahsil edilirse"). The route is computed twice, with and without the received cheques, and the two are
compared here; the screens read this one block (`CashRadar.cheque_route`) and never decide it on their own.

A cheque we gave is an outflow that can be presented any day, so it stays in the route (the careful side) and is only
labelled as a cheque in the week's breakdown; no sentence needs to say "if paid" about it.
"""

from __future__ import annotations

from typing import Any

from app.services.radar_items import RadarItem

CHEQUE_INSTRUMENTS = ("cheque", "promissory_note")
PHRASE = "çek tahsil edilirse"


def is_cheque(item: RadarItem) -> bool:
    return item.instrument in CHEQUE_INSTRUMENTS


def cheque_cents(items: list[RadarItem]) -> int:
    return sum(i.amount_cents for i in items if is_cheque(i))


def _first_below_zero(balances: list[int]) -> int | None:
    return next((i for i, b in enumerate(balances) if b < 0), None)


def cheque_route(known: bool, with_cheques: list[int], without: list[int], received: list[int], given: list[int]) -> dict[str, Any] | None:
    """What the received cheques change in the route. None when no cheque falls in the 13 weeks.

    `with_cheques` / `without`: the week-end balances with and without the received cheques; `received` / `given`: the
    cheque cents per week. A figure "depends" on the cheque when the number or the week it names changes without it.
    """
    total = sum(received)
    if total <= 0 and sum(given) <= 0:
        return None
    gap_with, gap_without = _first_below_zero(with_cheques), _first_below_zero(without)
    low_with, low_without = min(with_cheques), min(without)
    return {
        "received_cents": total,
        "given_cents": sum(given),
        "gap_depends": known and gap_with != gap_without,
        "lowest_depends": known and low_with != low_without,
        "end_depends": total > 0,
        "phrase": PHRASE,
        # Where the route would first go below zero if no received cheque is collected (1-based; None: it would not).
        "gap_week_without": None if gap_without is None else gap_without + 1,
        "lowest_cents_without": low_without,
    }
