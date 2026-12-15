"""What the owner already answered for a Monday briefing: found once, repeated answers change nothing.

One decision record per briefing (its id names the week). The same answer again returns it; a different answer
replaces it in the record's own chain (`monday_briefing.record_briefing_response`). The briefing's GET carries
`answer`, so the screen shows what is on record instead of asking again.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision_log import DecisionLog

RESPONSES = ("done", "deferred", "dismissed")


async def existing_log(db: AsyncSession, org_id: str, briefing_id: str) -> DecisionLog | None:
    """The one decision record of this briefing, if it was answered (answering again changes it, it adds no row)."""
    recent = (
        await db.execute(
            select(DecisionLog)
            .where(DecisionLog.org_id == org_id)
            .order_by(DecisionLog.created_at.desc())
            .limit(200)
        )
    ).scalars()
    return next(
        (
            d
            for d in recent
            if isinstance(d.expected, dict)
            and d.expected.get("source") == "monday_briefing"
            and d.expected.get("briefing_id") == briefing_id
        ),
        None,
    )


def same_answer(log: DecisionLog, response: str, note: str | None) -> bool:
    actual = log.actual if isinstance(log.actual, dict) else {}
    return actual.get("owner_response") == response and (actual.get("note") or None) == (note or None)


async def current_answer(db: AsyncSession, org_id: str, briefing_id: str) -> dict[str, Any] | None:
    """What the owner answered for this briefing, as the screen shows it; None when it was not answered."""
    log = await existing_log(db, org_id, briefing_id)
    actual = log.actual if log is not None and isinstance(log.actual, dict) else None
    if actual is None or actual.get("owner_response") not in RESPONSES:
        return None
    return {
        "response": actual["owner_response"],
        "label": actual.get("owner_response_label"),
        "answered_at": actual.get("responded_at"),
        "decision_id": log.id if log is not None else None,
    }


