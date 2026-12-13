"""How late each customer has paid in the past: history, never a forecast.

Read from closed receivables that have both a due date and a CONFIRMED bank match. The day a receivable was
paid is the day of its last confirmed match; proposed and rejected matches never count. A receivable's days late
may be negative (paid before the due day).

Counterparties are grouped by the ledger's own key: `OpenItem.counterparty` exactly as stored (aliases the owner
confirmed are already applied when the document is read in); names are never compared loosely here. The days are
currency-agnostic: a customer's invoices in two currencies count together, since a day is a day. No amount is read,
so nothing is summed across currencies.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch

MIN_CLOSED = 3        # fewer closed receivables than this say too little: nothing is shown
RECENT_CLOSED = 10    # the most recent closed receivables the history is read from


async def customer_delay_history(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """Per customer with at least `MIN_CLOSED` closed, dated, confirmed-paid receivables: how many days after the
    due day they paid, over their most recent `RECENT_CLOSED`. Sorted by name."""
    rows = await db.execute(
        select(OpenItem.id, OpenItem.counterparty, OpenItem.due_date, OpenItemMatch.matched_on)
        .join(OpenItemMatch, OpenItemMatch.open_item_id == OpenItem.id)
        .where(
            OpenItem.org_id == org_id, OpenItem.direction == "receivable", OpenItem.status == "settled",
            OpenItem.due_date.is_not(None), OpenItem.counterparty.is_not(None),
            OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed",
        )
    )
    paid_on: dict[str, tuple[str, Any, Any]] = {}   # item id -> (counterparty, due, last confirmed match day)
    for item_id, counterparty, due, matched in rows:
        if not counterparty.strip():
            continue
        prior = paid_on.get(item_id)
        if prior is None or matched > prior[2]:
            paid_on[item_id] = (counterparty, due, matched)
    by_customer: dict[str, list[tuple[Any, int]]] = {}
    for counterparty, due, matched in paid_on.values():
        by_customer.setdefault(counterparty, []).append((matched, (matched - due).days))
    out: list[dict[str, Any]] = []
    for name, entries in sorted(by_customer.items()):
        if len(entries) < MIN_CLOSED:
            continue
        days = [d for _, d in sorted(entries, key=lambda e: e[0])[-RECENT_CLOSED:]]
        out.append({
            "counterparty": name, "closed_count": len(days), "average_delay_days": round(sum(days) / len(days)),
            "earliest_delay_days": min(days), "latest_delay_days": max(days),
        })
    return out
