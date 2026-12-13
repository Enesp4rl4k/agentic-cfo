"""What a briefing action was about: the open items it named, as they stood when it was shown.

The weekly briefing used to keep only the counterparty's name inside its title, so nothing could honestly be
checked against the bank later. The references below are written into the decision's frozen `expected`
(`monday_briefing.record_briefing_response`); `services/decision_outcome.py` reads them back. History starts
from the day this ships: older rows have no ids and are read as unknown, never guessed.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def item_ref(row: Mapping[str, Any], direction: str, currency: str) -> dict[str, Any]:
    """One open item as it stood: id, the date it was planned for, the document's date, the amount still due."""
    return {
        "id": row["id"],
        "direction": direction,  # receivable | payable
        "due_date": row.get("due_date"),
        "expected_date": row.get("expected_date") or row.get("due_date"),
        "amount_cents": int(row["amount_cents"]),
        "currency": currency,
    }


def frozen_references(action_type: str, items: list[dict[str, Any]], shown_on: str) -> dict[str, Any]:
    """The keys added to `expected`. `shown_on` is the first day of the week the briefing covers."""
    refs: dict[str, Any] = {
        "open_item_ids": [i["id"] for i in items],
        "open_items": [dict(i) for i in items],
        "shown_on": shown_on,
    }
    if action_type == "defer_payment" and items:
        refs["original_due_date"] = items[0].get("expected_date")  # the date the payment was planned for then
    return refs
