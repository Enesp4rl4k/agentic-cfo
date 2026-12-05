"""The months a stored analysis result covers, said as what the data proves.

The P&L page (`/pnl?job=...`) shows a result that was computed once, over the whole of one
run's rows. It cannot be re-cut by a period afterwards, so it offers no period selector (unlike
the ledger, `ledger_period.py`); what it can do is say which months its rows fall in, in the
ledger's own vocabulary ("YYYY-MM", both ends included), and whether the last of them is still
running. Nothing is filled in: months the rows do not touch are counted as missing, and a result
with no dated rows says it does not know its period.
"""
from __future__ import annotations

import re
from typing import Any

from app.services.ledger_period import current_month

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _span(start: str, end: str) -> int:
    return (int(end[:4]) * 12 + int(end[5:7])) - (int(start[:4]) * 12 + int(start[5:7])) + 1


def _unknown() -> dict[str, Any]:
    return {
        "start": None, "end": None, "months_with_data": 0, "span_months": 0,
        "source": None, "incomplete": False, "selectable": False,
    }


def covered_period(data: dict[str, Any], today_month: str | None = None) -> dict[str, Any]:
    """{start, end, months_with_data, span_months, source, incomplete, selectable} of a stored result.

    `source` is "ledger" when the result was read from the company ledger (it then carries the
    period the ledger was read for) and "file" when it was computed from one run's own rows (the
    months of its dated rows). `incomplete`: the last month is the current one, so its figures are
    to date. `selectable` is always False: a stored result is not sliceable by a period.
    `months_with_data` below `span_months` means months inside the range that hold no row.
    """
    now = today_month or current_month()
    ledger = data.get("period") if data.get("source") == "ledger" else None
    if isinstance(ledger, dict) and _MONTH_RE.match(str(ledger.get("start") or "")) \
            and _MONTH_RE.match(str(ledger.get("end") or "")):
        start, end = str(ledger["start"]), str(ledger["end"])
        held = ledger.get("months")
        return {
            "start": start, "end": end,
            "months_with_data": held if isinstance(held, int) else 0,
            "span_months": _span(start, end), "source": "ledger",
            "incomplete": start <= now <= end, "selectable": False,
        }
    series = (data.get("cashflow") or {}).get("monthly_series") or []
    months = sorted({
        str(m["month"]) for m in series
        if isinstance(m, dict) and _MONTH_RE.match(str(m.get("month") or ""))
    })
    if not months:
        return _unknown()
    return {
        "start": months[0], "end": months[-1], "months_with_data": len(months),
        "span_months": _span(months[0], months[-1]), "source": "file",
        "incomplete": months[0] <= now <= months[-1],
        "selectable": False,
    }
