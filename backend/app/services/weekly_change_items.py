"""Open items that closed, fell due or were promised since the picture the owner was last shown.

Part of "Geçen haftadan bu yana ne değişti" (`weekly_change`). Every function answers from the records and says,
per record, whether the world moved or the books only learned something (`origin`):

- the baseline is an instant (`cutoff`, when last week's picture was written down). A record created after it is
  something we learned since; a payment dated before the day of the picture but matched after it was money that
  had already moved ("new_data"); a payment dated after that day is a movement since ("world"); the same day
  cannot be told apart ("undetermined").
- amounts are in each item's own currency and totalled per currency, never across.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise, totals_by_currency
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch

WORLD = "world"
NEW_DATA = "new_data"
UNDETERMINED = "undetermined"
RECORD_LIMIT = 50
ORIGINS = (WORLD, NEW_DATA, UNDETERMINED)


def aware(value: datetime) -> datetime:
    """A stored instant as aware UTC (SQLite hands back naive values; the API stores UTC)."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def moved_origin(day: date, cutoff_day: date) -> str:
    """Was money that moved on `day` news in the world, or only news to us, given a picture written on `cutoff_day`?"""
    if day > cutoff_day:
        return WORLD
    return NEW_DATA if day < cutoff_day else UNDETERMINED


def totals(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per-currency count and amount of `records` (each has `currency` and `amount_cents`)."""
    sums = totals_by_currency(records, lambda r: int(r["amount_cents"] or 0), "")
    counts = totals_by_currency(records, lambda _r: 1, "")
    return [{"currency": c, "count": counts[c], "amount_cents": sums[c]} for c in sorted(sums)]


def block(records: list[dict[str, Any]]) -> dict[str, Any]:
    """One row's body: the count, the totals per currency, how many records are which origin, and the records."""
    return {
        "count": len(records),
        "is_empty": not records,
        "totals": totals(records),
        "origins": {o: sum(1 for r in records if r.get("origin") == o) for o in ORIGINS},
        "records": records[:RECORD_LIMIT],
        "more": max(0, len(records) - RECORD_LIMIT),
    }


def _record(item: OpenItem, **extra: Any) -> dict[str, Any]:
    return {
        "id": item.id, "label": item.counterparty or item.description, "amount_cents": item.amount_cents - item.paid_cents,
        "currency": normalise(item.currency), "due_date": item.due_date.isoformat() if item.due_date else None,
        "instrument": item.instrument, "direction": item.direction, **extra,
    }


async def _confirmed(db: AsyncSession, org_id: str, ids: list[str]) -> dict[str, list[OpenItemMatch]]:
    found: dict[str, list[OpenItemMatch]] = {}
    if not ids:
        return found
    rows = (await db.execute(
        select(OpenItemMatch).where(
            OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed", OpenItemMatch.open_item_id.in_(ids),
        )
    )).scalars()
    for m in rows:
        found.setdefault(m.open_item_id, []).append(m)
    return found


async def settled_since(
    db: AsyncSession, org_id: str, direction: str, cutoff: datetime, cutoff_day: date
) -> list[dict[str, Any]]:
    """Items of `direction` that were open when the picture was written (known then, not fully paid then) and are
    settled now. `paid_on` is the day of the last confirmed movement; `origin` says which side news it is."""
    after = (await db.execute(
        select(OpenItemMatch.open_item_id).where(
            OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed", OpenItemMatch.created_at > cutoff
        ).distinct()
    )).scalars().all()
    if not after:
        return []
    items = (await db.execute(
        select(OpenItem).where(
            OpenItem.org_id == org_id, OpenItem.id.in_(list(after)), OpenItem.direction == direction,
            OpenItem.status == "settled",
        ).order_by(OpenItem.id)
    )).scalars().all()
    matches = await _confirmed(db, org_id, [i.id for i in items])
    out = []
    for item in items:
        mine = matches.get(item.id, [])
        paid_then = sum(m.amount_cents for m in mine if aware(m.created_at) <= cutoff)
        if aware(item.created_at) > cutoff or paid_then >= item.amount_cents or not mine:
            continue  # not known then, or already settled in that picture
        paid_on = max(m.matched_on for m in mine)
        out.append({**_record(item, paid_on=paid_on.isoformat(), origin=moved_origin(paid_on, cutoff_day)),
                    "amount_cents": item.amount_cents})
    return sorted(out, key=lambda r: (r["paid_on"], r["id"]))


async def newly_overdue(
    db: AsyncSession, org_id: str, direction: str, cutoff: datetime, baseline_day: date, today: date
) -> list[dict[str, Any]]:
    """Open items of `direction` whose due date has passed (before `today`) and that the picture did not show as
    overdue: the due date fell on or after the picture's day, or the item was not known then (created since)."""
    items = (await db.execute(
        select(OpenItem).where(
            OpenItem.org_id == org_id, OpenItem.direction == direction, OpenItem.status == "open",
            OpenItem.due_date.is_not(None), OpenItem.due_date < today,
        ).order_by(OpenItem.due_date, OpenItem.id)
    )).scalars().all()
    out = []
    for item in items:
        if item.amount_cents - item.paid_cents <= 0:
            continue
        learned_since = aware(item.created_at) > cutoff
        if learned_since:
            out.append(_record(item, origin=NEW_DATA, days_overdue=(today - item.due_date).days))
        elif item.due_date >= baseline_day:
            out.append(_record(item, origin=WORLD, days_overdue=(today - item.due_date).days))
    return out


async def items_by_id(db: AsyncSession, org_id: str, ids: list[str]) -> dict[str, OpenItem]:
    if not ids:
        return {}
    rows = (await db.execute(select(OpenItem).where(OpenItem.org_id == org_id, OpenItem.id.in_(ids)))).scalars()
    return {i.id: i for i in rows}


async def created_since(db: AsyncSession, org_id: str, ids: list[str], cutoff: datetime) -> set[str]:
    """Which of these items were created after the picture was written."""
    return {i.id for i in (await items_by_id(db, org_id, ids)).values() if aware(i.created_at) > cutoff}
