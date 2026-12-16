"""What the bank data later shows about a weekly-briefing decision. Read-only; it claims nothing about why.

The decision's frozen `expected` names the open items the action was about (`briefing_references`). Here those
items are compared with the CONFIRMED settlement matches that came afterwards (`OpenItemMatch`).

Per currency (currencies are never summed together):
  expected_cents  the amount still due on the named items when the briefing was shown
  matched_cents   confirmed matches on those items dated on or after the day the briefing was shown, each item
                  counted at most up to its own expected amount
  matched_on      the latest such match date
  status          confirmed  confirmed matches cover the expected amount
                  partial    some, not all
                  not_yet    no confirmed match (a `proposed` match is never counted); `overdue_days` says how many
                             days past the planned date it is, `due_on` which date, separately
                  unknown    the decision names no item, or the item no longer exists
  before_response true when some counted money arrived before the day the owner answered; it is still reported

There is no "success" and no cause: only what was expected and what the bank data shows. A payable's deferral is read
from an approved payment-plan change and the confirmed payment date, else unknown. The owner's answer is carried
separately, as a statement.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.payment_plan_change import PaymentPlanChange

CONFIRMED, PARTIAL, NOT_YET, UNKNOWN = "confirmed", "partial", "not_yet", "unknown"
SCAN_LIMIT = 500  # newest decisions looked at; briefings are weekly, so this is years
STATEMENT_LABEL = "Sahibin beyanı"


@dataclass(frozen=True)
class Payment:
    """A confirmed settlement match."""

    open_item_id: str
    amount_cents: int
    matched_on: date


def _day(value: Any) -> date | None:
    try:
        return datetime.fromisoformat(str(value)).date() if value else None
    except ValueError:
        return None


def _unknown(reason: str, kind: str | None) -> dict[str, Any]:
    return {"status": UNKNOWN, "kind": kind, "unknown_reason": reason, "currencies": [], "missing_item_count": 0,
            "deferral": None}


def _currency_line(currency: str, rows: list[tuple[dict[str, Any], list[Payment]]], today: date,
                   responded: date | None) -> dict[str, Any]:
    expected = sum(i["amount_cents"] for i, _ in rows)
    # each item counts at most up to its own expected amount, so one overpaid item cannot cover another
    matched = sum(min(sum(p.amount_cents for p in ps), i["amount_cents"]) for i, ps in rows)
    counted = [p for _, ps in rows for p in ps]
    latest = max((p.matched_on for p in counted), default=None)
    status = CONFIRMED if matched >= expected else PARTIAL if matched > 0 else NOT_YET
    due = max((d for i, _ in rows if (d := _day(i.get("expected_date") or i.get("due_date")))), default=None)
    overdue = (today - due).days if status != CONFIRMED and due and today > due else 0
    return {
        "currency": currency, "expected_cents": expected, "matched_cents": matched,
        "matched_on": latest.isoformat() if latest else None, "status": status,
        "due_on": due.isoformat() if due else None, "overdue_days": overdue,
        "before_response": bool(responded and any(p.matched_on < responded for p in counted)),
    }


def _deferral(expected: dict[str, Any], item: dict[str, Any], paid: list[Payment], covered: bool,
              plan_to: date | None) -> dict[str, Any]:
    """Was the payable paid on/after the date an approved change moved it to? Without that date: unknown."""
    paid_on = max((p.matched_on for p in paid), default=None) if covered else None
    if plan_to is None:
        state = UNKNOWN  # nobody recorded a new date, so there is nothing to compare the payment with
    elif paid_on is None:
        state = NOT_YET
    else:
        state = "paid_on_or_after_new_date" if paid_on >= plan_to else "paid_before_new_date"
    return {
        "state": state,
        "original_due_date": expected.get("original_due_date") or item.get("expected_date"),
        "new_date": plan_to.isoformat() if plan_to else None,
        "paid_on": paid_on.isoformat() if paid_on else None,
    }


def compute_outcome(
    expected: dict[str, Any], responded_at: Any, present_ids: set[str], payments: list[Payment],
    plan_dates: dict[str, date], today: date,
) -> dict[str, Any]:
    """Pure: the stored `expected`, the answer's time, the ids that still exist, confirmed matches, approved new dates."""
    kind = {"defer_payment": "deferral", "early_collection": "collection", "collection_followup": "collection"}.get(
        str(expected.get("action_type")))
    items = [i for i in expected.get("open_items") or [] if isinstance(i, dict) and i.get("id")]
    if not items:
        return _unknown("no_item_ids", kind)  # a decision written before the ids were kept, or an action without an invoice
    shown = _day(expected.get("shown_on"))
    responded = _day(responded_at)
    here = [i for i in items if i["id"] in present_ids]
    if not here:
        return _unknown("items_missing", kind)
    by_item: dict[str, list[Payment]] = {}
    for p in payments:
        if shown is None or p.matched_on >= shown:  # money that moved before the briefing was shown is not its outcome
            by_item.setdefault(p.open_item_id, []).append(p)
    groups: dict[str, list[tuple[dict[str, Any], list[Payment]]]] = {}
    for item in here:
        groups.setdefault(item.get("currency") or "unknown", []).append((item, by_item.get(item["id"], [])))
    lines = [_currency_line(c, rows, today, responded) for c, rows in sorted(groups.items())]
    statuses = {line["status"] for line in lines}
    deferral = None
    if kind == "deferral":
        first = here[0]
        deferral = _deferral(expected, first, by_item.get(first["id"], []),
                             any(line["status"] == CONFIRMED for line in lines), plan_dates.get(first["id"]))
    return {"status": statuses.pop() if len(statuses) == 1 else PARTIAL, "kind": kind, "unknown_reason": None,
            "currencies": lines, "missing_item_count": len(items) - len(here), "deferral": deferral}


def _frozen_text(expected: dict[str, Any], key: str) -> str | None:
    """A string the briefing froze into `expected`, as it was; null for a record written before it was kept.
    Never rebuilt from today's data: a text that was not stored is unknown, not reconstructed."""
    value = expected.get(key)
    return value if isinstance(value, str) and value.strip() else None


def _statement(d: DecisionLog) -> dict[str, Any]:
    actual = d.actual if isinstance(d.actual, dict) else {}
    return {"label": STATEMENT_LABEL, "response": actual.get("owner_response"),
            "response_label": actual.get("owner_response_label"), "responded_at": actual.get("responded_at"),
            "note": actual.get("note"), "verified": False}  # the owner's word until a bank line confirms it


async def briefing_outcomes(
    db: AsyncSession, org_id: str, *, limit: int = 20, offset: int = 0, today: date | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """The organisation's briefing decisions (newest first) with their outcome, and the total there are."""
    from app.core.clock import business_today

    today = today or business_today()
    logs = (await db.execute(select(DecisionLog).where(DecisionLog.org_id == org_id)
                             .order_by(DecisionLog.created_at.desc()).limit(SCAN_LIMIT))).scalars().all()
    briefing = [d for d in logs if isinstance(d.expected, dict) and d.expected.get("source") == "monday_briefing"]
    page = briefing[offset: offset + limit]
    ids = sorted({i["id"] for d in page for i in d.expected.get("open_items") or [] if isinstance(i, dict) and i.get("id")})
    present: set[str] = set()
    payments: list[Payment] = []
    plans: list[PaymentPlanChange] = []
    if ids:
        present = set((await db.execute(select(OpenItem.id).where(OpenItem.org_id == org_id, OpenItem.id.in_(ids)))).scalars())
        payments = [Payment(m.open_item_id, m.amount_cents, m.matched_on) for m in (await db.execute(
            select(OpenItemMatch).where(OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed",
                                        OpenItemMatch.open_item_id.in_(ids)))).scalars()]
        plans = list((await db.execute(select(PaymentPlanChange).where(
            PaymentPlanChange.org_id == org_id, PaymentPlanChange.status == "approved",
            PaymentPlanChange.open_item_id.in_(ids)).order_by(PaymentPlanChange.decided_at))).scalars())
    out = []
    for d in page:
        mine = {i["id"] for i in d.expected.get("open_items") or [] if isinstance(i, dict) and i.get("id")}
        shown = _day(d.expected.get("shown_on"))
        plan_dates = {p.open_item_id: p.to_date for p in plans
                      if p.open_item_id in mine and (shown is None or (p.decided_at and p.decided_at.date() >= shown))}
        actual = d.actual if isinstance(d.actual, dict) else {}
        outcome = compute_outcome(d.expected, actual.get("responded_at"), present & mine,
                                  [p for p in payments if p.open_item_id in mine], plan_dates, today)
        created = d.created_at if d.created_at.tzinfo else d.created_at.replace(tzinfo=UTC)
        out.append({
            "decision_id": d.id, "topic": d.topic, "created_at": created.isoformat(),
            "action_type": d.expected.get("action_type"), "briefing_id": d.expected.get("briefing_id"),
            # The id the owner's statement is recorded under: one per action, the week's id on older records.
            "statement_target": d.expected.get("statement_target") or d.expected.get("briefing_id"),
            "expected_amount_cents": d.expected.get("expected_amount_cents"),
            # What the owner was shown and the week it covers, both frozen when they answered (null on older records).
            "shown_text": _frozen_text(d.expected, "shown_text"),
            "week_start": _frozen_text(d.expected, "week_start"),
            "owner_statement": _statement(d), "outcome": outcome,
        })
    return out, len(briefing)
