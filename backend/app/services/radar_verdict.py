"""The one rule for whether the radar may say anything about the week's cash.

The radar's route is a starting balance plus dated items. A route from a starting balance that is older than the
staleness limit (`radar_balance_stale_after_days`, the limit `balance_age` flags with `stale`) says nothing about THIS
week: it is a fact about a past day. So the verdict has four states and every surface that states it (the radar page,
the weekly summary, the print sheet, the Monday briefing, the morning brief) reads this one function instead of
deciding "gap" or "clear" on its own:

- ``no_balance``: no proven balance; a gap is not claimed and neither is its absence.
- ``stale``: the freshest statement is older than the limit; no verdict at all, only what is missing.
- ``gap``: a current balance and the route goes below zero.
- ``clear``: a current balance and the route does not go below zero.
"""
from __future__ import annotations

from typing import Any

NO_BALANCE = "no_balance"
STALE = "stale"
GAP = "gap"
CLEAR = "clear"

_MONTHS_TR = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)  # fmt: skip

UPLOAD_PATH = "/baglan"


def _date_tr(iso: str) -> str:
    year, month, day = (int(x) for x in str(iso)[:10].split("-"))
    return f"{day} {_MONTHS_TR[month - 1]} {year}"


def stale_sentence(as_of: str, age_days: int) -> str:
    """What replaces the verdict when the freshest statement is too old (the same words the screens carry)."""
    return (
        f"Son ekstre {_date_tr(as_of)} — {age_days} gün önce. "
        "Bu haftanın nakit durumu bu veriyle söylenemez."
    )


def cash_verdict(starting_cash_cents: int | None, opening: Any, shortfall: Any) -> dict[str, Any]:
    """{"state", "as_of", "age_days", "text", "upload_path"}: what the radar may say about this week's cash.

    `opening` is the radar's `OpeningCash` (or None), `shortfall` its first gap (or None). `text` is set only when
    the verdict is the missing-data state; the gap and clear sentences are the screens' own (they carry the figures).
    """
    if starting_cash_cents is None:
        return {"state": NO_BALANCE, "as_of": None, "age_days": None, "text": None, "upload_path": UPLOAD_PATH}
    if opening is not None and opening.stale:
        return {
            "state": STALE, "as_of": opening.as_of, "age_days": opening.age_days,
            "text": stale_sentence(opening.as_of, opening.age_days), "upload_path": UPLOAD_PATH,
        }
    state = GAP if shortfall is not None else CLEAR
    return {
        "state": state, "as_of": opening.as_of if opening else None, "age_days": opening.age_days if opening else None,
        "text": None, "upload_path": UPLOAD_PATH,
    }


def may_state_cash(verdict: dict[str, Any]) -> bool:
    """A balance, a week-end balance or a gap may be stated only when the verdict is gap or clear."""
    return verdict["state"] in (GAP, CLEAR)
