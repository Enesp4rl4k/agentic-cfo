"""Promised payment days since the picture the owner was last shown: kept, passed, new.

The owner's chase marks (`receivable_chase`, the owner's statements) carry the day a customer said they would pay.
Three plain groups, each a list of dated facts; nothing says one thing caused another:

- `kept`: the promised day fell in the period and a confirmed bank movement is dated on or before it.
- `passed`: the promised day fell in the period and there is no confirmed movement on or before it
  (`still_open` says whether the receivable is open now).
- `new`: the first promise for the receivable was written down after the day of the picture.

The period is the picture's day up to, not including, today. Whatever the owner recorded is the owner's statement:
a role that may not read statements is given `restricted` and no records.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise
from app.models.open_item import OpenItem
from app.services.weekly_change_items import block, items_by_id, moved_origin

GROUPS = ("kept", "passed", "new")


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _first_promise_day(mark: dict[str, Any]) -> date | None:
    """The day the first promise for this receivable was written down (the line's oldest `chased` with a day)."""
    days = [_day(h.get("on")) for h in mark.get("history") or [] if h.get("kind") == "chased" and h.get("promised_on")]
    known = [d for d in days if d is not None]
    return min(known) if known else None


def _record(item: OpenItem, mark: dict[str, Any], promised: date, **extra: Any) -> dict[str, Any]:
    return {
        "id": item.id, "label": item.counterparty or item.description, "currency": normalise(item.currency),
        "amount_cents": item.amount_cents - item.paid_cents if item.status == "open" else item.amount_cents,
        "promised_on": promised.isoformat(), "matched_on": mark.get("matched_on"), "still_open": item.status == "open",
        "path": f"/bu-hafta#soz-{item.id}", **extra,
    }


def _classify(item: OpenItem, mark: dict[str, Any], baseline_day: date, today: date, cutoff_day: date) -> dict[str, dict[str, Any]]:
    promised = _day(mark.get("promised_on"))
    if promised is None:
        return {}
    out: dict[str, dict[str, Any]] = {}
    matched = _day(mark.get("matched_on"))
    if baseline_day <= promised < today:
        if matched is not None and matched <= promised:
            out["kept"] = _record(item, mark, promised, origin=moved_origin(matched, cutoff_day))
        else:
            out["passed"] = _record(item, mark, promised)
    first = _first_promise_day(mark)
    if first is not None and first > cutoff_day:
        out["new"] = _record(item, mark, promised)
    return out


async def promise_changes(
    db: AsyncSession, org_id: str, marks: list[dict[str, Any]], *, baseline_day: date, cutoff_day: date, today: date
) -> dict[str, Any]:
    """`marks`: the standing chase marks (`receivable_chase.standing_chases`), read once by the caller."""
    marks = [m for m in marks if _day(m.get("promised_on"))]
    items = await items_by_id(db, org_id, [m["open_item_id"] for m in marks])
    groups: dict[str, list[dict[str, Any]]] = {g: [] for g in GROUPS}
    for mark in marks:
        item = items.get(mark["open_item_id"])
        if item is None or item.direction != "receivable":
            continue
        for group, record in _classify(item, mark, baseline_day, today, cutoff_day).items():
            groups[group].append(record)
    for rows in groups.values():
        rows.sort(key=lambda r: (r["promised_on"], r["id"]))
    return {"restricted": False, **{g: block(rows) for g, rows in groups.items()}}


def annotate_promised(records: list[dict[str, Any]], marks: list[dict[str, Any]] | None) -> int | None:
    """Tag each collected/paid record with the day a customer promised (None: none was recorded). Returns how many
    had a promise, or None when the caller may not read the owner's statements (the records are left untagged)."""
    if marks is None:
        return None
    promised = {m["open_item_id"]: m["promised_on"] for m in marks if _day(m.get("promised_on"))}
    for r in records:
        r["promised_on"] = promised.get(r["id"])
    return sum(1 for r in records if r["promised_on"])
