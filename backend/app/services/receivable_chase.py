"""The owner's word that they chased an overdue receivable ("Aradım / hatırlattım").

A statement, not a proof: nothing here has seen the customer pay or even answer. It is kept in the decision
record (`DecisionKind.OWNER_STATEMENT`, target `open_item`), which is append-only: marking again, or taking the
mark back, is a NEW decision that supersedes the standing one, so the history stays a line. The open item, the
cash radar and its expected dates are never read or changed here: a chase moves no money and no date.
"""
from __future__ import annotations

from datetime import UTC, date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today, business_tz
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services import decisions

TARGET_TYPE = "open_item"
CHASED = "chased"
CHASE_WITHDRAWN = "chase_withdrawn"
MAX_NOTE_CHARS = 200
# The customer's promised day is kept in the statement's `after` as an ISO day. A promise may be a few days old
# when the owner writes it down late, and is never a year away: beyond that it is a typing mistake.
PROMISE_PAST_DAYS = 14
PROMISE_AHEAD_DAYS = 366
_LIST_LIMIT = 1000
_HISTORY_LIMIT = 10_000


class ChaseRefused(Exception):
    """The mark cannot be made or taken back; `detail` is the sentence for the owner."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


async def _standing(db: AsyncSession, org_id: str, item_id: str) -> Decision | None:
    rows, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE, target_id=item_id,
        current_only=True, limit=1,
    )
    return rows[0] if rows else None


def _check_open_receivable(item: OpenItem) -> None:
    if item.direction != "receivable":
        raise ChaseRefused("Yalnızca alacaklar için hatırlatma işaretlenir.")
    if item.status != "open":
        raise ChaseRefused("Bu alacak artık açık değil.")


def _record(
    item: OpenItem, user_id: str, outcome: str, note: str | None, prior: Decision | None,
    promised_on: date | None = None,
) -> Any:
    after: dict[str, Any] = {"verification": "owner_stated"}
    if promised_on is not None:
        after["promised_on"] = promised_on.isoformat()
    return dict(  # noqa: C408
        org_id=str(item.org_id), kind=DecisionKind.OWNER_STATEMENT, target_type=TARGET_TYPE, target_id=item.id,
        outcome=outcome, decided_via=DecidedVia.HUMAN, decided_by=user_id, reason=note,
        evidence_refs=[{"type": "open_item", "id": item.id}],
        after=after,
        supersedes_id=prior.id if prior else None,
    )


def _check_promise(promised_on: date | None) -> None:
    if promised_on is None:
        return
    today = business_today()
    if promised_on < today - timedelta(days=PROMISE_PAST_DAYS) or promised_on > today + timedelta(days=PROMISE_AHEAD_DAYS):
        raise ChaseRefused("Söz verilen tarih geçmişte çok geride ya da bir yıldan uzakta; tarihi kontrol edin.")


async def mark_chased(
    db: AsyncSession, *, user_id: str, item: OpenItem, note: str | None, promised_on: date | None = None,
) -> Decision:
    """Record that the owner says they chased this receivable, and the day the customer said they would pay, if
    the owner was told one. Marking again with a different note, day or promise replaces them; the same mark again adds nothing."""
    _check_open_receivable(item)
    _check_promise(promised_on)
    text = (note or "").strip() or None
    if text is not None and len(text) > MAX_NOTE_CHARS:
        raise ChaseRefused(f"Not en çok {MAX_NOTE_CHARS} karakter olabilir.")
    prior = await _standing(db, str(item.org_id), item.id)
    if prior is not None and prior.outcome == CHASED and prior.reason == text and _promised(prior) == (
        promised_on.isoformat() if promised_on else None
    ):
        return prior  # the same mark again: what is recorded stays, no second record is added
    return await decisions.record_decision(db, **_record(item, user_id, CHASED, text, prior, promised_on))


async def withdraw_chase(db: AsyncSession, *, user_id: str, item: OpenItem) -> Decision:
    """Take the mark back. Refused when there is no standing mark."""
    prior = await _standing(db, str(item.org_id), item.id)
    if prior is None or prior.outcome != CHASED:
        raise ChaseRefused("Bu alacakta geri alınacak bir hatırlatma işareti yok.")
    return await decisions.record_decision(db, **_record(item, user_id, CHASE_WITHDRAWN, None, prior))


def business_day(decision: Decision) -> str:
    when = decision.decided_at if decision.decided_at.tzinfo else decision.decided_at.replace(tzinfo=UTC)
    return when.astimezone(business_tz()).date().isoformat()


def _promised(decision: Decision) -> str | None:
    value = (decision.after or {}).get("promised_on")
    return value if isinstance(value, str) else None


def _history_entry(decision: Decision) -> dict[str, Any]:
    return {"kind": decision.outcome, "on": business_day(decision), "promised_on": _promised(decision), "note": decision.reason}


async def _confirmed_match_days(db: AsyncSession, org_id: str, item_ids: list[str]) -> dict[str, list[date]]:
    """The days confirmed bank matches moved money onto these items. Proposed and rejected matches are not here."""
    if not item_ids:
        return {}
    rows = await db.execute(
        select(OpenItemMatch.open_item_id, OpenItemMatch.matched_on).where(
            OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed", OpenItemMatch.open_item_id.in_(item_ids),
        )
    )
    days: dict[str, list[date]] = {}
    for item_id, day in rows:
        days.setdefault(item_id, []).append(day)
    return days


async def standing_chases(db: AsyncSession, org_id: str, *, item_id: str | None = None) -> list[dict[str, Any]]:
    """The receivables the owner says they chased, as they stand now (taken-back marks are not listed).

    Each carries the customer's promised day when the owner gave one, the latest confirmed bank match on or after
    the day it was said (None when there is none), and the whole line of statements about it, oldest first.
    """
    rows, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE, target_id=item_id,
        current_only=True, limit=_LIST_LIMIT,
    )
    standing = [r for r in rows if r.outcome == CHASED]
    if not standing:
        return []
    ids = [r.target_id for r in standing]
    every, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE, target_id=item_id,
        limit=_HISTORY_LIMIT,
    )
    lines: dict[str, list[dict[str, Any]]] = {}
    for r in reversed(every):   # list_decisions is newest first
        if r.target_id in ids:
            lines.setdefault(r.target_id, []).append(_history_entry(r))
    matches = await _confirmed_match_days(db, org_id, ids)
    out: list[dict[str, Any]] = []
    for r in standing:
        said = business_day(r)
        after_said = [d for d in matches.get(r.target_id, []) if d.isoformat() >= said]
        out.append({
            "open_item_id": r.target_id, "chased_on": said, "note": r.reason, "promised_on": _promised(r),
            "recorded_by": r.decided_by,
            "matched_on": max(after_said).isoformat() if after_said else None,
            "history": lines.get(r.target_id, []),
        })
    return out
