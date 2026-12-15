"""The records behind a payment-reminder draft: which customers have receivables past their due date, what the
draft rests on, what is unknown about it, and the history of drafts the owner prepared.

Read-only except `record_prepared`, which writes ONE statement into the decision record (`owner_statement`,
target `customer_reminder`): "this person prepared / copied a reminder draft of this tone for these items". It
is the owner's word about their own act, like the "Aradım" mark; it is never proof that anything was sent (the
product cannot know) and it moves no money and no date. See `reminder_draft.py` for the text itself.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.core.invoice_identity import is_unique_id, key_number, party_token
from app.models.decision import DecidedVia, DecisionKind
from app.models.open_item import OpenItem
from app.models.organization import Organization
from app.models.user import User
from app.services import decisions
from app.services.customer_contacts import contact_view
from app.services.customer_groups import active_links, build_customers, linked_tokens
from app.services.receivable_chase import business_day, standing_chases
from app.services.reminder_draft import (
    TONES,
    Promise,
    ReminderItem,
    build_text,
    full_table,
    ordered,
    promise_of,
    totals,
)

TARGET_TYPE = "customer_reminder"
PREPARED = "reminder_prepared"
ACTIONS = ("copied", "mail_opened", "whatsapp_opened")
HISTORY_LIMIT = 20
BASIS_LIMIT = 500
_ALL_LIMIT = 2000


def document_number(document_id: str | None) -> str | None:
    """The invoice number a person would recognise, or None when the record only holds an ETTN (a UUID)."""
    text = (document_id or "").strip()
    if not text:
        return None
    if text.startswith("inv:"):
        return key_number(text)
    return None if "-" in text and is_unique_id(text) else text


def _remaining(item: OpenItem) -> int:
    return item.amount_cents - item.paid_cents


async def _receivables(db: AsyncSession, org_id: str) -> list[OpenItem]:
    rows = await db.execute(
        select(OpenItem).where(
            OpenItem.org_id == org_id, OpenItem.direction == "receivable", OpenItem.status == "open",
            OpenItem.counterparty.is_not(None),
        ).limit(_ALL_LIMIT)
    )
    return [r for r in rows.scalars() if _remaining(r) > 0]


def _token(org_id: str, item: OpenItem) -> str | None:
    return party_token(org_id, item.counterparty)


def _overdue(group: list[OpenItem], today: date) -> list[OpenItem]:
    return [i for i in group if i.due_date is not None and i.due_date < today]


def _reminder_item(item: OpenItem) -> ReminderItem:
    return ReminderItem(
        id=item.id, document_no=document_number(item.document_id), issue_date=item.issue_date,
        due_date=item.due_date or item.issue_date,   # only called on overdue items: the due date is there
        amount_cents=_remaining(item), paid_cents=item.paid_cents, currency=item.currency,
        description=item.description, payment_note=item.payment_note,
    )


def _customer_name(items: list[OpenItem]) -> str:
    """The way the records most often spell this customer (the first spelling on a tie)."""
    names = Counter((i.counterparty or "").strip() for i in items)
    return max(names, key=lambda n: (names[n], -list(names).index(n)))


def _promise_days(marks: list[dict[str, Any]], ids: set[str]) -> list[date]:
    out = []
    for mark in marks:
        if mark["open_item_id"] in ids and mark.get("promised_on"):
            try:
                out.append(date.fromisoformat(mark["promised_on"]))
            except ValueError:
                continue
    return out


async def _history(db: AsyncSession, org_id: str, token: str | set[str] | None, limit: int) -> list[dict[str, Any]]:
    """Prepared drafts, newest first: of one customer token, of every token the owner declared the same customer
    (a set), or of all customers (None)."""
    rows, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE,
        target_id=token if isinstance(token, str) else None, limit=limit if not isinstance(token, set) else _ALL_LIMIT,
    )
    rows = [r for r in rows if r.outcome == PREPARED and (not isinstance(token, set) or r.target_id in token)]
    rows = rows[:limit]
    people = dict((await db.execute(
        select(User.id, User.full_name).where(User.id.in_({r.decided_by for r in rows if r.decided_by}))
    )).all()) if rows else {}
    out = []
    for r in rows:
        after = r.after or {}
        out.append({
            "id": r.id, "target_id": r.target_id, "on": business_day(r), "tone": after.get("tone"), "action": after.get("action"),
            "item_count": after.get("item_count", 0), "totals": after.get("totals", []),
            "by": people.get(r.decided_by),
        })
    return out


async def prepared_history(db: AsyncSession, org_id: str, token: str | set[str] | None, limit: int) -> list[dict[str, Any]]:
    """The drafts the owner prepared for one customer token, newest first (the customer card lists them too)."""
    return await _history(db, org_id, token, limit)


async def _group(db: AsyncSession, org_id: str, item_id: str) -> tuple[list[OpenItem], str] | None:
    """Every open receivable of the customer of `item_id`, and the customer's token; None when it has no name."""
    base = await db.get(OpenItem, item_id)
    token = _token(org_id, base) if base is not None else None
    if token is None:
        return None
    same = linked_tokens(token, await active_links(db, org_id))   # spellings the owner declared one customer
    return [i for i in await _receivables(db, org_id) if _token(org_id, i) in same], token


def _contact_unknown(contact: dict[str, Any]) -> list[tuple[str, int]]:
    """Nothing held: one code. One of the two held: the code of the one missing. Both held: none."""
    if not contact["email"] and not contact["phone"]:
        return [("contact_not_held", 1)]
    return [("contact_email_not_held", 0 if contact["email"] else 1), ("contact_phone_not_held", 0 if contact["phone"] else 1)]


def _unknowns(
    overdue: list[OpenItem], undated: int, promise: Promise, tone: str, earlier: bool, contact: dict[str, Any],
) -> list[dict[str, Any]]:
    """What the record does not say, as codes the screen words. Always: any dispute; contact details when missing."""
    codes: list[tuple[str, int]] = [
        ("document_no_missing", sum(1 for i in overdue if document_number(i.document_id) is None)),
        ("no_due_date", undated),
        ("payment_note", sum(1 for i in overdue if i.payment_note)),
        ("partly_paid", sum(1 for i in overdue if i.paid_cents > 0)),
        ("promise_dates_differ", 1 if promise.state == "several" else 0),
        ("earlier_reminder_not_recorded", 1 if tone != "nazik" and not earlier else 0),
        *_contact_unknown(contact),
        ("dispute_not_tracked", 1),
    ]
    return [{"code": c, "count": n} for c, n in codes if n]


async def draft_for(db: AsyncSession, org_id: str, item_id: str, tone: str) -> dict[str, Any] | None:
    """The draft for the customer of `item_id`; None when that item names no customer. Reads, writes nothing."""
    found = await _group(db, org_id, item_id)
    if found is None:
        return None
    group, token = found
    today = business_today()
    overdue = _overdue(group, today)
    undated = sum(1 for i in group if i.due_date is None)
    org = await db.get(Organization, org_id)
    company = org.name if org is not None else ""
    marks = await standing_chases(db, org_id)
    mine = {i.id for i in overdue}
    promise = promise_of(_promise_days(marks, mine), today)
    same = linked_tokens(token, await active_links(db, org_id))
    history = await _history(db, org_id, same, HISTORY_LIMIT)
    contact = await contact_view(db, org_id, same)
    earlier = bool(history) or any(m["open_item_id"] in mine for m in marks)
    items = [_reminder_item(i) for i in overdue]
    customer = _customer_name(group)
    text = build_text(company=company, customer=customer, items=items, tone=tone, promise=promise, today=today) if items else None
    basis = [
        {
            "id": i.id, "document_no": i.document_no, "issue_date": i.issue_date.isoformat(),
            "due_date": i.due_date.isoformat(), "days_overdue": i.days_overdue(today), "amount_cents": i.amount_cents,
            "paid_cents": i.paid_cents, "currency": i.currency, "description": i.description,
            "payment_note": i.payment_note, "in_message": n < (text or {}).get("listed", 0),
        }
        for n, i in enumerate(ordered(items)[:BASIS_LIMIT])
    ]
    return {
        "token": token, "customer": customer, "open_item_id": item_id, "company": company, "tone": tone, "tones": list(TONES),
        "today": today.isoformat(),
        "subject": text["subject"] if text else None, "body": text["body"] if text else None,
        "full_table": full_table(items, today) if items else None,
        "listed": text["listed"] if text else 0, "hidden": text["hidden"] if text else 0,
        "item_count": len(items), "totals": totals(items), "basis": basis, "basis_truncated": len(items) > BASIS_LIMIT,
        "promise": {"state": promise.state, "dates": [d.isoformat() for d in promise.dates], "suggested": promise.suggested},
        "unknowns": _unknowns(overdue, undated, promise, tone, earlier, contact),
        # What the owner typed on the customer card; both None when nothing is held (nothing is pre-filled or guessed).
        "contact": {k: contact[k] for k in ("email", "phone", "phone_display", "contact_person")} | {"from_card": contact["held"]},
        "history": history,
    }


async def customers(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """Customers with at least one receivable past its due date: what is owed per currency, how late, the promise
    state and the last time a draft was prepared. A customer whose promised day has not come is listed, not hidden,
    but marked not suggested and put last."""
    today = business_today()
    # One row per customer: spellings the owner declared the same customer are one row, as on the customer card.
    merged = build_customers(org_id, await _receivables(db, org_id), await active_links(db, org_id))
    marks = await standing_chases(db, org_id)
    newest = await _history(db, org_id, None, _ALL_LIMIT)   # newest first
    out = []
    for customer in merged.values():
        group = customer.items
        overdue = _overdue(group, today)
        if not overdue:
            continue
        items = [_reminder_item(i) for i in overdue]
        promise = promise_of(_promise_days(marks, {i.id for i in overdue}), today)
        oldest = ordered(items)[0]
        entry = next((e for e in newest if e["target_id"] in customer.tokens), None)
        out.append({
            "customer": _customer_name(group), "open_item_id": oldest.id, "item_count": len(items),
            "totals": totals(items), "max_days_overdue": oldest.days_overdue(today),
            "promise": {"state": promise.state, "dates": [d.isoformat() for d in promise.dates], "suggested": promise.suggested},
            "last_prepared": {"on": entry["on"], "tone": entry["tone"], "action": entry["action"]} if entry else None,
        })
    out.sort(key=lambda c: (not c["promise"]["suggested"], -c["max_days_overdue"], c["customer"].casefold()))
    return out


class NothingToRemind(Exception):
    """The customer has no receivable past its due date: there is nothing to prepare a reminder for."""


async def _prepared_today(
    db: AsyncSession, org_id: str, token: str, tone: str, action: str, item_ids: set[str],
) -> bool:
    """The same draft (customer, tone, way, items) was already written down today: a second click adds no record."""
    today = business_today().isoformat()
    rows, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE, target_id=token, limit=20,
    )
    return any(
        r.outcome == PREPARED and business_day(r) == today
        and (r.after or {}).get("tone") == tone and (r.after or {}).get("action") == action
        and {ref.get("id") for ref in r.evidence_refs or []} == item_ids
        for r in rows
    )


async def record_prepared(
    db: AsyncSession, *, org_id: str, user_id: str, item_id: str, tone: str, action: str,
) -> dict[str, Any]:
    """Write the owner's statement that they prepared the draft (copied it, or opened it in their own mail or chat
    app). The items are read again here, never taken from the caller. Commits nothing."""
    draft = await draft_for(db, org_id, item_id, tone)
    if draft is None or not draft["item_count"]:
        raise NothingToRemind
    ids = [b["id"] for b in draft["basis"]]
    if await _prepared_today(db, org_id, draft["token"], tone, action, set(ids[:decisions.MAX_EVIDENCE_REFS])):
        return {"customer": draft["customer"], "tone": tone, "action": action, "item_count": draft["item_count"]}
    await decisions.record_decision(
        db, org_id=org_id, kind=DecisionKind.OWNER_STATEMENT, target_type=TARGET_TYPE, target_id=draft["token"],
        outcome=PREPARED, decided_via=DecidedVia.HUMAN, decided_by=user_id,
        evidence_refs=[{"type": "open_item", "id": i} for i in ids[:decisions.MAX_EVIDENCE_REFS]],
        after={
            "verification": "owner_stated", "customer": draft["customer"], "tone": tone, "action": action,
            "item_count": draft["item_count"], "totals": draft["totals"],
        },
    )
    return {"customer": draft["customer"], "tone": tone, "action": action, "item_count": draft["item_count"]}
