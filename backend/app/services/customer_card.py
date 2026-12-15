"""Müşteri kartı: everything the records say about one customer, side by side, and nothing they do not.

Built from the receivables the company already holds (`OpenItem`), its confirmed bank matches, the owner's own
statements (promised days, prepared reminder drafts) and the decision record, plus the contact details the owner typed
in. Nothing is written here, nothing is asked of a model, and nothing is a verdict: payment behaviour is counted facts
over a stated period (`customer_behaviour`), there is no score, no rating and no ranking of customers.

Money is shown per currency and never added across currencies. A paid day is the day of the last CONFIRMED bank match
(`OpenItemMatch.matched_on`); the card says so. Every row carries the name it was written under, also in a merged view.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from datetime import date
from itertools import pairwise
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.core.currency_totals import normalise, totals_by_currency
from app.models.decision import Decision
from app.models.open_item import OpenItem
from app.models.user import User
from app.services import customer_behaviour as behaviour
from app.services import customer_sources as sources
from app.services.customer_contacts import contact_view
from app.services.customer_groups import Customer, active_links, similar
from app.services.receivable_chase import business_day, standing_chases
from app.services.reminder_customers import document_number, prepared_history

ROW_LIMIT = 500
DECISION_LIMIT = 100
HISTORY_LIMIT = 20
_REMINDER_TARGET = "customer_reminder"   # shown in its own section, not twice


def remaining(item: OpenItem) -> int:
    return item.amount_cents - item.paid_cents


def money_totals(items: Collection[OpenItem], value: Any) -> list[dict[str, Any]]:
    """One line per currency: how many items and the sum of `value(item)`. Currencies are never added together."""
    sums = totals_by_currency(items, value)
    counts = Counter(normalise(i.currency) for i in items)
    return [{"currency": c, "count": counts[c], "amount_cents": sums[c]} for c in sorted(sums)]


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _open_row(item: OpenItem, today: date, src: dict[str, Any] | None) -> dict[str, Any]:
    due = item.due_date
    return {
        "id": item.id, "counterparty": item.counterparty, "document_no": document_number(item.document_id),
        "issue_date": item.issue_date.isoformat(), "due_date": due.isoformat() if due else None,
        "days_overdue": (today - due).days if due and due < today else None,
        "days_remaining": (due - today).days if due and due >= today else None,
        "amount_cents": item.amount_cents, "paid_cents": item.paid_cents, "remaining_cents": remaining(item),
        "currency": normalise(item.currency), "payment_note": item.payment_note, "source": src,
    }


def _closed_row(item: OpenItem, paid: sources.Paid | None, src: dict[str, Any] | None, bank: dict[str, Any] | None) -> dict[str, Any]:
    due = item.due_date
    return {
        "id": item.id, "counterparty": item.counterparty, "document_no": document_number(item.document_id),
        "due_date": due.isoformat() if due else None, "paid_on": paid.on.isoformat() if paid else None,
        "delay_days": (paid.on - due).days if paid and due else None,
        "amount_cents": item.amount_cents, "currency": normalise(item.currency), "source": src, "bank": bank,
    }


def promise_state(item: OpenItem, promised: date, matched_on: date | None, today: date) -> str:
    """Said as plain dates: `kept` (a confirmed bank match on or before the promised day), `paid_after` (matched
    later), `closed_no_match` (closed with no match to date it), `upcoming` (open, the day has not passed) or
    `passed` (open, the day has passed). Nothing says one thing caused another."""
    if item.status == "settled":
        if matched_on is None:
            return "closed_no_match"
        return "kept" if matched_on <= promised else "paid_after"
    return "upcoming" if promised >= today else "passed"


async def _names(db: AsyncSession, ids: set[str | None]) -> dict[str, str]:
    wanted = sorted(i for i in ids if i)
    if not wanted:
        return {}
    return dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(wanted)))).all())


async def _promises(db: AsyncSession, org_id: str, by_id: dict[str, OpenItem], today: date) -> dict[str, Any]:
    marks = [m for m in await standing_chases(db, org_id) if m["open_item_id"] in by_id]
    people = await _names(db, {m.get("recorded_by") for m in marks})
    rows = []
    for mark in marks:
        promised = _day(mark.get("promised_on"))
        if promised is None:
            continue
        item = by_id[mark["open_item_id"]]
        days = [h["promised_on"] for h in mark["history"] if h["kind"] == "chased" and h["promised_on"]]
        rows.append({
            "open_item_id": item.id, "counterparty": item.counterparty, "document_no": document_number(item.document_id),
            "promised_on": promised.isoformat(), "recorded_on": mark["chased_on"], "matched_on": mark["matched_on"], "recorded_by": people.get(mark.get("recorded_by")),
            "changed_times": sum(1 for a, b in pairwise(days) if a != b), "note": mark["note"],
            "state": promise_state(item, promised, _day(mark["matched_on"]), today),
            "amount_cents": remaining(item) if item.status == "open" else item.amount_cents, "currency": normalise(item.currency),
        })
    rows.sort(key=lambda r: (r["promised_on"], r["open_item_id"]), reverse=True)
    counts = Counter(r["state"] for r in rows)
    return {
        "rows": rows[:ROW_LIMIT], "given": len(rows), "kept": counts["kept"], "paid_after": counts["paid_after"],
        "passed": counts["passed"], "upcoming": counts["upcoming"], "closed_no_match": counts["closed_no_match"],
        "chased_without_promise": len([m for m in marks if _day(m.get("promised_on")) is None]),
    }


async def _decisions(
    db: AsyncSession, org_id: str, targets: set[str], kinds: Collection[str] | None, docs: dict[str, str | None],
) -> list[dict[str, Any]]:
    found: list[Decision] = []
    for part in sources.chunks(sorted(targets)):
        clauses = [Decision.org_id == org_id, Decision.target_id.in_(part), Decision.target_type != _REMINDER_TARGET]
        if kinds is not None:
            clauses.append(Decision.kind.in_(list(kinds)))
        found += list((await db.execute(select(Decision).where(*clauses))).scalars())
    found.sort(key=lambda d: (d.decided_at, d.id), reverse=True)
    found = found[:DECISION_LIMIT]
    people = await _names(db, {d.decided_by for d in found})
    return [{
        "id": d.id, "kind": d.kind, "outcome": d.outcome, "on": business_day(d), "by": people.get(d.decided_by or ""),
        "decided_via": d.decided_via, "document_no": docs.get(d.target_id),
    } for d in found]


async def customer_card(
    db: AsyncSession, org_id: str, customer: Customer, customers: dict[str, Customer], *,
    can_edit: bool, readable_kinds: Collection[str] | None, truncated: bool,
) -> dict[str, Any]:
    """The card of `customer`: `customers` is every customer of the organisation (for the similar-name list)."""
    today = business_today()
    items = customer.items
    by_id = {i.id: i for i in items}
    open_items = sorted((i for i in items if i.status == "open" and remaining(i) > 0), key=lambda i: (i.due_date is None, i.due_date, i.id))
    closed = [i for i in items if i.status == "settled"]
    matches = await sources.confirmed_matches(db, org_id, [i.id for i in closed])
    paid = {i.id: p for i in closed if (p := sources.last_paid(matches.get(i.id, ())))}
    in_period = [i for i in closed if i.id in paid and behaviour.in_period(paid[i.id].on, today)]
    shown_closed = sorted(in_period, key=lambda i: (paid[i.id].on, i.id), reverse=True)[:ROW_LIMIT]
    shown_open = open_items[:ROW_LIMIT]
    invoice = await sources.invoice_sources(db, org_id, [*shown_open, *shown_closed])
    bank = await sources.bank_sources(db, org_id, {i.id: paid[i.id] for i in shown_closed})
    measured = behaviour.measure([behaviour.ClosedItem(i.id, i.due_date, paid[i.id].on if i.id in paid else None) for i in closed], today)
    links = [lk for lk in await active_links(db, org_id) if lk.token_a in customer.tokens and lk.token_b in customer.tokens]
    people = await _names(db, {lk.created_by for lk in links})
    history: list[dict[str, Any]] = []
    for token in sorted(customer.tokens):
        history += await prepared_history(db, org_id, token, HISTORY_LIMIT)
    history = sorted(history, key=lambda h: (h["on"], h["id"]), reverse=True)[:HISTORY_LIMIT]
    docs = {i.id: document_number(i.document_id) for i in items}
    link_ids = {lk.id for lk in links}
    match_ids = {m.id: m.open_item_id for ms in matches.values() for m in ms}
    targets = {*by_id, *match_ids, *link_ids, *customer.tokens}
    return {
        "key": customer.key, "name": customer.name, "today": today.isoformat(), "can_edit": can_edit,
        "spellings": [{"name": n, "count": c} for n, c in sorted(customer.spellings.items(), key=lambda kv: (-kv[1], kv[0]))],
        "links": [{"id": lk.id, "name_a": lk.name_a, "name_b": lk.name_b, "on": lk.created_at.date().isoformat(), "by": people.get(lk.created_by or "")} for lk in links],
        "similar": [{"key": o.key, "name": o.name, "spellings": sorted(o.spellings), "item_count": len(o.items)} for o in similar(customer, customers.values())],
        "open": {"rows": [_open_row(i, today, invoice.get(i.id)) for i in shown_open], "count": len(open_items),
                 "totals": money_totals(open_items, remaining), "truncated": len(open_items) > ROW_LIMIT},
        "collected": {"rows": [_closed_row(i, paid[i.id], invoice.get(i.id), bank.get(i.id)) for i in shown_closed], "count": len(in_period),
                      "totals": money_totals(in_period, lambda i: i.amount_cents), "truncated": len(in_period) > ROW_LIMIT},
        "behaviour": measured,
        "promises": await _promises(db, org_id, by_id, today),
        "reminders": history,
        "decisions": await _decisions(db, org_id, targets, readable_kinds, {**docs, **{m: docs.get(i) for m, i in match_ids.items()}}),
        "contact": await contact_view(db, org_id, customer.tokens),
        "customers_truncated": truncated,
    }
