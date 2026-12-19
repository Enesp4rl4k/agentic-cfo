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

from app.services.essential_obligations import ESSENTIALS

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


def runway_unknown_sentence(as_of: str, age_days: int) -> str:
    """The runway of a balance that is too old: said as unknown, never as a number (the same words every screen carries)."""
    return (
        f"Nakit pisti: bilinmiyor — son ekstre {age_days} gün önce ({_date_tr(as_of)}). "
        "Güncel bir ekstre yüklenince hesaplanır."
    )


def balance_figures(known: bool, stale: bool, as_of: str | None, age_days: int | None) -> dict[str, Any]:
    """THE one question every figure that starts from the balance asks: {"available", "reason", "text"}.

    Runway months, the week the route goes below zero, the lowest balance, the financing need, the proposals sized by
    the gap and every week-end balance are derived from the starting balance; none of them may be stated while
    `available` is False (`reason`: ``no_balance`` or ``stale``, `text` the sentence that replaces them). What does
    not depend on the balance (dated payments, open invoices with their days, whom to call) stays and is labelled as such.
    """
    if not known:
        return {"available": False, "reason": NO_BALANCE, "text": None}
    if stale and as_of is not None and age_days is not None:
        return {"available": False, "reason": STALE, "text": stale_sentence(as_of, age_days)}
    return {"available": True, "reason": None, "text": None}


def cash_verdict(
    starting_cash_cents: int | None, opening: Any, shortfall: Any, entered_items: int | None = None,
    missing_essentials: Any = None,
) -> dict[str, Any]:
    """{"state", "as_of", "age_days", "text", "upload_path"}: what the radar may say about this week's cash.

    `opening` is the radar's `OpeningCash` (or None), `shortfall` its first gap (or None). `text` is set only when
    the verdict is the missing-data state; the gap and clear sentences are the screens' own (they carry the figures).
    `evidence` says what a "clear" rests on: "entered" when items a person entered fall in the weeks AND rent, payroll and
    tax are each among them; "partial" when something was entered but one of those three is still missing (`missing`
    names them: the screens say what the figures show and what is missing, never "your cash does not go negative");
    "history" when the weeks hold only what the statement history suggests (nothing was entered). None when not known.
    `missing_essentials` None means "not told": treated as all three missing (no reassurance without evidence).
    """
    figures_as_of = opening.as_of if opening is not None else None
    figures_age = opening.age_days if opening is not None else None
    figures = balance_figures(
        starting_cash_cents is not None, bool(opening is not None and opening.stale), figures_as_of, figures_age,
    )
    if figures["reason"] == NO_BALANCE:
        return {"state": NO_BALANCE, "as_of": None, "age_days": None, "text": None, "upload_path": UPLOAD_PATH}
    if figures["reason"] == STALE:
        return {
            "state": STALE, "as_of": figures_as_of, "age_days": figures_age,
            "text": figures["text"], "upload_path": UPLOAD_PATH,
        }
    state = GAP if shortfall is not None else CLEAR
    missing = list(ESSENTIALS if missing_essentials is None else missing_essentials)
    evidence = None
    if entered_items is not None:
        evidence = "history" if entered_items <= 0 else ("partial" if missing else "entered")
    return {
        "state": state, "as_of": opening.as_of if opening else None, "age_days": opening.age_days if opening else None,
        "text": None, "upload_path": UPLOAD_PATH, "evidence": evidence, "missing": missing,
    }


def may_state_cash(verdict: dict[str, Any]) -> bool:
    """A balance, a week-end balance or a gap may be stated only when the verdict is gap or clear."""
    return verdict["state"] in (GAP, CLEAR)
