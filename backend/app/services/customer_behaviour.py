"""How a customer has paid, as counted facts over a stated period. Measured, never judged or forecast.

What is counted. Receivables of the customer that are CLOSED (settled) and whose payment day falls in the last 12
months. The payment day is `OpenItemMatch.matched_on` of the item's LAST confirmed bank match: the day the money
moved on the bank line, not the day someone confirmed the match, and not the day the invoice was marked anything. A
receivable paid in parts counts once, on the day of the part that closed it. Proposed and rejected matches never
count. A receivable closed without a due date, or without a confirmed bank match, is counted apart ("not measured")
and enters no figure.

What is said. Of the measurable ones: how many were paid on or before the due day, how many after it, and for the
late ones the median and the longest delay in days. Fewer than `MIN_CLOSED` measurable receivables say only that
there are too few: no percentage, no median, no sentence that sounds like a verdict. The days do not depend on a
currency and no amount is read here, so nothing is added across currencies.

Pure functions, no I/O: `customer_card.py` reads the records and calls these.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from statistics import median
from typing import Any

MIN_CLOSED = 3          # fewer measurable closed receivables than this: "not enough records to measure"
PERIOD_MONTHS = 12


@dataclass(frozen=True)
class ClosedItem:
    """A settled receivable: its due day (None when the document gave none) and the day of its last confirmed match."""

    id: str
    due_date: date | None
    paid_on: date | None


def period_start(today: date, months: int = PERIOD_MONTHS) -> date:
    """The same calendar day `months` earlier (29 February falls back to 28 February)."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    month += 1
    day = today.day
    while True:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1


def in_period(day: date | None, today: date) -> bool:
    return day is not None and period_start(today) <= day <= today


def _round_half(value: float) -> int | float:
    return int(value) if float(value).is_integer() else value


def measure(items: Sequence[ClosedItem], today: date) -> dict[str, Any]:
    """The facts for the closed receivables whose payment day is inside the period (`items` may hold older ones)."""
    inside = [i for i in items if in_period(i.paid_on, today)]
    measurable = [i for i in inside if i.due_date is not None and i.paid_on is not None]
    delays = [(i.paid_on - i.due_date).days for i in measurable if i.paid_on and i.due_date]
    on_time = sum(1 for d in delays if d <= 0)
    late = sorted(d for d in delays if d > 0)
    enough = len(measurable) >= MIN_CLOSED
    return {
        "period_start": period_start(today).isoformat(), "period_end": today.isoformat(), "months": PERIOD_MONTHS,
        "min_closed": MIN_CLOSED,
        "closed_in_period": len(inside),
        "measured": len(measurable),
        "not_measured_no_due_date": sum(1 for i in inside if i.due_date is None),
        # Closed, but no confirmed bank match says when: their period is unknown, so they are in no figure above.
        "closed_without_match": sum(1 for i in items if i.paid_on is None),
        "enough": enough,
        "on_time": on_time if enough else None,
        "late": len(late) if enough else None,
        "median_delay_days": _round_half(median(late)) if enough and late else None,
        "longest_delay_days": late[-1] if enough and late else None,
    }
