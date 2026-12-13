"""The owner's word that they chased an overdue receivable ("Aradım / hatırlattım").

A statement, not a proof: nothing here has seen the customer pay or even answer. It is kept in the decision
record (`DecisionKind.OWNER_STATEMENT`, target `open_item`), which is append-only: marking again, or taking the
mark back, is a NEW decision that supersedes the standing one, so the history stays a line. The open item, the
cash radar and its expected dates are never read or changed here: a chase moves no money and no date.
"""
from __future__ import annotations

from datetime import UTC
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.open_item import OpenItem
from app.services import decisions

TARGET_TYPE = "open_item"
CHASED = "chased"
CHASE_WITHDRAWN = "chase_withdrawn"
MAX_NOTE_CHARS = 200
_LIST_LIMIT = 1000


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


def _record(item: OpenItem, user_id: str, outcome: str, note: str | None, prior: Decision | None) -> Any:
    return dict(  # noqa: C408
        org_id=str(item.org_id), kind=DecisionKind.OWNER_STATEMENT, target_type=TARGET_TYPE, target_id=item.id,
        outcome=outcome, decided_via=DecidedVia.HUMAN, decided_by=user_id, reason=note,
        evidence_refs=[{"type": "open_item", "id": item.id}],
        after={"verification": "owner_stated"},
        supersedes_id=prior.id if prior else None,
    )


async def mark_chased(db: AsyncSession, *, user_id: str, item: OpenItem, note: str | None) -> Decision:
    """Record that the owner says they chased this receivable. Marking again replaces the note and the day."""
    _check_open_receivable(item)
    text = (note or "").strip() or None
    if text is not None and len(text) > MAX_NOTE_CHARS:
        raise ChaseRefused(f"Not en çok {MAX_NOTE_CHARS} karakter olabilir.")
    prior = await _standing(db, str(item.org_id), item.id)
    return await decisions.record_decision(db, **_record(item, user_id, CHASED, text, prior))


async def withdraw_chase(db: AsyncSession, *, user_id: str, item: OpenItem) -> Decision:
    """Take the mark back. Refused when there is no standing mark."""
    prior = await _standing(db, str(item.org_id), item.id)
    if prior is None or prior.outcome != CHASED:
        raise ChaseRefused("Bu alacakta geri alınacak bir hatırlatma işareti yok.")
    return await decisions.record_decision(db, **_record(item, user_id, CHASE_WITHDRAWN, None, prior))


def business_day(decision: Decision) -> str:
    when = decision.decided_at if decision.decided_at.tzinfo else decision.decided_at.replace(tzinfo=UTC)
    return when.astimezone(business_tz()).date().isoformat()


async def standing_chases(db: AsyncSession, org_id: str) -> list[dict[str, Any]]:
    """The receivables the owner says they chased, as they stand now (taken-back marks are not listed)."""
    rows, _ = await decisions.list_decisions(
        db, org_id, kind=DecisionKind.OWNER_STATEMENT.value, target_type=TARGET_TYPE,
        current_only=True, limit=_LIST_LIMIT,
    )
    return [
        {"open_item_id": r.target_id, "chased_on": business_day(r), "note": r.reason}
        for r in rows if r.outcome == CHASED
    ]
