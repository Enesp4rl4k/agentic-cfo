"""Müşteriler: the list of customers with what is open and when the owner last did something about them.

One line per customer (spellings the owner declared one are one line), with the open total PER CURRENCY, the oldest
number of days a receivable is past its due date, the owner's last promised day, and the last day a reminder draft
was prepared. There is no score, no rating and no ordering by how good or bad a payer someone is: the screen sorts by
the facts shown, and money is never added across currencies, so it is not a sort key.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.services.customer_card import money_totals, remaining
from app.services.customer_contacts import held_tokens
from app.services.customer_groups import Customer
from app.services.receivable_chase import standing_chases
from app.services.reminder_customers import prepared_history

_ALL = 2000


def _oldest_overdue(open_items: list[Any], today: date) -> int | None:
    days = [(today - i.due_date).days for i in open_items if i.due_date is not None and i.due_date < today]
    return max(days) if days else None


async def customer_list(db: AsyncSession, org_id: str, customers: dict[str, Customer]) -> list[dict[str, Any]]:
    today = business_today()
    marks = [m for m in await standing_chases(db, org_id) if m.get("promised_on")]
    promised_by_item = {m["open_item_id"]: m for m in marks}
    prepared: dict[str, str] = {}
    for entry in await prepared_history(db, org_id, None, _ALL):
        prepared.setdefault(entry["target_id"], entry["on"])         # newest first: the first seen is the latest
    held = await held_tokens(db, org_id)
    out = []
    for customer in customers.values():
        open_items = [i for i in customer.items if i.status == "open" and remaining(i) > 0]
        mine = [promised_by_item[i.id] for i in customer.items if i.id in promised_by_item]
        last_promise = max(mine, key=lambda m: (m["chased_on"], m["open_item_id"]), default=None)
        reminded = [prepared[t] for t in customer.tokens if t in prepared]
        out.append({
            "key": customer.key, "name": customer.name, "spelling_count": len(customer.spellings),
            "open_count": len(open_items), "open_totals": money_totals(open_items, remaining),
            "oldest_overdue_days": _oldest_overdue(open_items, today),
            "last_promise": {"promised_on": last_promise["promised_on"], "recorded_on": last_promise["chased_on"]} if last_promise else None,
            "last_reminder_prepared": max(reminded) if reminded else None,
            "contact_held": bool(customer.tokens & held),
        })
    out.sort(key=lambda r: (r["name"].casefold(), r["key"]))
    return out

