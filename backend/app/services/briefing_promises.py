"""The customers' promised payment days, said back to the owner in the Monday briefing and on /bu-hafta.

The owner called a customer and was told a day; `receivable_chase` kept it (`promised_on`, with its history).
Here that record is read again when the week comes, in three plain groups:

- `this_week`: the receivable is still open and the promised day is in the briefing week.
- `broken` ("Sözü geçenler"): the promised day is before the week and the receivable is still open.
- `kept` ("Sözünde ödeyenler"): the promised day was in the previous week and a confirmed bank movement is dated
  on or before it. Two dates are stated side by side; nothing says one caused the other.

Amounts are in each item's own currency and are totalled per currency, never across. The cash radar does not use
a promised day (it places a receivable by its due date and the customer's usual delay); `radar_line` says so.
Whatever the owner recorded is the owner's statement: a viewer does not read it (the route trims it).
"""
from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import fmt_money, normalise
from app.models.open_item import OpenItem
from app.models.user import User
from app.services.briefing_text import tr_date
from app.services.receivable_chase import standing_chases

GROUPS = ("this_week", "broken", "kept")
EMAIL_LINES_PER_GROUP = 10
_TITLES = {
    "this_week": "Bu hafta söz verilen tahsilatlar",
    "broken": "Sözü geçenler (söz verilen tarih geçti, alacak hâlâ açık)",
    "kept": "Sözünde ödeyenler, geçen hafta (söz verilen tarih ve bankada eşleşen ödeme tarihi)",
}


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def promise_moves(history: list[dict[str, Any]]) -> int:
    """How many times the promised day was changed: each statement that names a day other than the one before it."""
    days = [h.get("promised_on") for h in history if h.get("kind") == "chased" and h.get("promised_on")]
    return sum(1 for before, after in pairwise(days) if before != after)


def _totals(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sums: dict[str, list[int]] = {}
    for item in items:
        slot = sums.setdefault(normalise(item["currency"]), [0, 0])
        slot[0] += 1
        slot[1] += item["amount_cents"]
    return [{"currency": c, "count": n, "amount_cents": total} for c, (n, total) in sorted(sums.items())]


def _group(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"items": items, "totals": _totals(items)}


async def promise_section(db: AsyncSession, org_id: str, week_start: date, week_end: date) -> dict[str, Any]:
    """The three groups for the week `week_start`..`week_end` (the briefing's own week). Always a dict: empty
    groups are an honest "nothing", and `is_empty` says so for the screen and the e-mail."""
    previous_start = week_start - timedelta(days=7)
    marks = [m for m in await standing_chases(db, org_id) if _day(m.get("promised_on"))]
    items = {
        i.id: i for i in (await db.execute(
            select(OpenItem).where(
                OpenItem.org_id == org_id, OpenItem.direction == "receivable", OpenItem.id.in_([m["open_item_id"] for m in marks]),
            )
        )).scalars()
    } if marks else {}
    people = dict((await db.execute(
        select(User.id, User.full_name).where(User.id.in_({m["recorded_by"] for m in marks if m.get("recorded_by")}))
    )).all()) if marks else {}
    groups: dict[str, list[dict[str, Any]]] = {g: [] for g in GROUPS}
    for mark in marks:
        item = items.get(mark["open_item_id"])
        promised = _day(mark["promised_on"])
        if item is None or promised is None:
            continue
        row = {
            "open_item_id": item.id, "counterparty": item.counterparty, "currency": normalise(item.currency),
            "promised_on": promised.isoformat(), "recorded_on": mark["chased_on"],
            "recorded_by": people.get(mark.get("recorded_by")), "moved": promise_moves(mark["history"]),
            "matched_on": None, "days_since_promise": None, "amount_cents": 0,
            "path": f"/bu-hafta#soz-{item.id}",
        }
        if item.status == "open":
            row["amount_cents"] = item.amount_cents - item.paid_cents
            if row["amount_cents"] <= 0:
                continue
            if week_start <= promised <= week_end:
                groups["this_week"].append(row)
            elif promised < week_start:
                groups["broken"].append({**row, "days_since_promise": (week_start - promised).days})
        else:
            matched = _day(mark.get("matched_on"))
            if matched is not None and previous_start <= promised < week_start and matched <= promised:
                groups["kept"].append({**row, "amount_cents": item.amount_cents, "matched_on": matched.isoformat()})
    groups["this_week"].sort(key=lambda r: (r["promised_on"], -r["amount_cents"]))
    groups["broken"].sort(key=lambda r: (-r["days_since_promise"], -r["amount_cents"]))
    groups["kept"].sort(key=lambda r: (r["promised_on"], -r["amount_cents"]))
    return {
        "week_start": week_start.isoformat(), "week_end": week_end.isoformat(),
        "previous_week_start": previous_start.isoformat(),
        **{g: _group(rows) for g, rows in groups.items()},
        "is_empty": not any(groups.values()),
    }


def _money_list(totals: list[dict[str, Any]]) -> str:
    return ", ".join(fmt_money(t["amount_cents"], t["currency"]) for t in totals)


def _line(group: str, row: dict[str, Any]) -> str:
    who = row["counterparty"] or "Adsız cari"
    parts = [f"{who}: {fmt_money(row['amount_cents'], row['currency'])}", f"söz verilen tarih: {tr_date(row['promised_on'])}"]
    if group == "broken":
        parts.append(f"üzerinden {row['days_since_promise']} gün geçti")
    if group == "kept":
        parts.append(f"bankada eşleşen ödeme: {tr_date(row['matched_on'])}")
    if row["moved"]:
        parts.append(f"söz tarihi {row['moved']} kez değişti")
    if row["recorded_by"] and group != "kept":
        parts.append(f"kaydeden: {row['recorded_by']}")
    return "; ".join(parts)


def section_lines(section: dict[str, Any] | None, base_url: str | None = None) -> list[str]:
    """The section as plain text, one block per non-empty group (empty groups and an empty section say nothing).

    With `base_url` every line ends with the link to its item, where the chase action is."""
    if not section or section.get("is_empty"):
        return []
    blocks = []
    for group in GROUPS:
        rows = section[group]["items"]
        if not rows:
            continue
        shown = rows[:EMAIL_LINES_PER_GROUP] if base_url else rows
        lines = [f"- {_line(group, r)}" + (f" {base_url}{r['path']}" if base_url else "") for r in shown]
        if len(shown) < len(rows):
            lines.append(f"- … ve {len(rows) - len(shown)} kalem daha")
        lines.append(f"Toplam: {_money_list(section[group]['totals'])}")
        blocks.append("\n".join([_TITLES[group], *lines]))
    return blocks


def shown_text(full_text: str, section: dict[str, Any] | None) -> str:
    """The sentence the owner was shown: the briefing's own text, then the promise lines when there were any."""
    blocks = section_lines(section)
    return full_text if not blocks else "\n\n".join([full_text, *blocks])


def frozen_promises(section: dict[str, Any] | None) -> dict[str, Any] | None:
    """What was shown, kept in the decision's `expected`: the items and dates per group (null when none were shown)."""
    if not section or section.get("is_empty"):
        return None
    return {g: [{k: r[k] for k in ("open_item_id", "amount_cents", "currency", "promised_on", "matched_on")}
                for r in section[g]["items"]] for g in GROUPS}


async def promised_totals(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """Per currency, the open receivables a customer has promised a day for (any day), in their own currency."""
    marks = [m for m in await standing_chases(db, org_id) if m.get("promised_on")]
    if not marks:
        return []
    rows = (await db.execute(
        select(OpenItem).where(
            OpenItem.org_id == org_id, OpenItem.direction == "receivable", OpenItem.status == "open",
            OpenItem.id.in_([m["open_item_id"] for m in marks]),
        )
    )).scalars().all()
    return _totals([
        {"currency": r.currency, "amount_cents": r.amount_cents - r.paid_cents}
        for r in rows if r.amount_cents - r.paid_cents > 0
    ])


async def radar_line(db: AsyncSession, org_id: str) -> str | None:
    """The cash radar's "not counted" line about promises, or None when there are none."""
    totals = await promised_totals(db, org_id)
    if not totals:
        return None
    return (
        "Söz verilen tahsilat tarihleri nakit öngörüsüne katılmadı "
        f"(radar alacağı vadesine ve müşterinin geçmiş gecikmesine göre yerleştirir), söz verilen açık alacaklar: {_money_list(totals)}"
    )
