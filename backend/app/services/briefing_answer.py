"""What the owner already answered for a Monday briefing's action: found once, repeated answers change nothing.

An answer belongs to the ACTION the owner was shown, not to the week. The action's identity is its kind, the thing
it is about (the open items it names, else its title) and the amount it rests on (`action_key`). One decision record
per (week, action): the same answer again returns it; a different answer replaces it in the record's own chain
(`monday_briefing.record_briefing_response`). When the week's proposed action changes (a new upload moved the top
receivable from Gama to Alfa) the new action is unanswered, the earlier answer is shown only as history
(`previous_answer`), and if the action comes back its own answer is shown again. The briefing's GET carries both,
so the screen never presents an answer as given to something the owner did not see.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision_log import DecisionLog

RESPONSES = ("done", "deferred", "dismissed")
TOPIC_PREFIX = "Pazartesi Bülteni: "


def action_key(action_type: str, title: str, amount_cents: int, item_ids: list[str]) -> str:
    """Stable identity of a proposed action: kind + subject (open items, else the title) + the amount it rests on."""
    subject = sorted(str(i) for i in item_ids) or [title]
    raw = json.dumps([action_type, subject, int(amount_cents)], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def key_for(briefing: Any) -> str:
    """The identity of the action a briefing proposes now."""
    ids = [i["id"] for i in briefing.action_items if isinstance(i, dict) and i.get("id")]
    return action_key(briefing.action_type, briefing.action_title, briefing.action_amount_cents, ids)


def action_currency(briefing: Any) -> str | None:
    """The currency the action's amount is in, read from the open items it names; None when it names none (never guessed)."""
    for item in briefing.action_items:
        if isinstance(item, dict) and isinstance(item.get("currency"), str) and item["currency"].strip():
            return item["currency"].strip().upper()
    return None


def title_of(log: DecisionLog) -> str:
    topic = log.topic or ""
    return topic[len(TOPIC_PREFIX):] if topic.startswith(TOPIC_PREFIX) else topic


def key_of_log(log: DecisionLog) -> str | None:
    """The action a record was answered for. Older records carry no stored key: it is rebuilt from what they froze."""
    exp = log.expected if isinstance(log.expected, dict) else {}
    if isinstance(exp.get("action_key"), str) and exp["action_key"]:
        return exp["action_key"]
    if not exp.get("action_type"):
        return None
    ids = [str(i) for i in exp.get("open_item_ids") or []]
    return action_key(str(exp["action_type"]), title_of(log), int(exp.get("expected_amount_cents") or 0), ids)


def statement_target(briefing_id: str, key: str) -> str:
    """Target of the owner's statement in the decision record: one chain per action, so answers never supersede each other."""
    return f"{briefing_id}:{key}"


async def _week_logs(db: AsyncSession, org_id: str, briefing_id: str) -> list[DecisionLog]:
    recent = (
        await db.execute(
            select(DecisionLog)
            .where(DecisionLog.org_id == org_id)
            .order_by(DecisionLog.created_at.desc())
            .limit(200)
        )
    ).scalars()
    return [
        d for d in recent
        if isinstance(d.expected, dict)
        and d.expected.get("source") == "monday_briefing"
        and d.expected.get("briefing_id") == briefing_id
    ]


async def existing_log(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> DecisionLog | None:
    """The one decision record of this action in this week, if it was answered (answering again changes it, it adds no row)."""
    return next((d for d in await _week_logs(db, org_id, briefing_id) if key_of_log(d) == key), None)


def same_answer(log: DecisionLog, response: str, note: str | None) -> bool:
    actual = log.actual if isinstance(log.actual, dict) else {}
    return actual.get("owner_response") == response and (actual.get("note") or None) == (note or None)


def _valid(log: DecisionLog) -> dict[str, Any] | None:
    actual = log.actual if isinstance(log.actual, dict) else None
    return actual if actual and actual.get("owner_response") in RESPONSES else None


async def current_answer(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> dict[str, Any] | None:
    """What the owner answered for THIS action, as the screen shows it; None when it was not answered."""
    log = await existing_log(db, org_id, briefing_id, key)
    actual = _valid(log) if log is not None else None
    if log is None or actual is None:
        return None
    return {
        "response": actual["owner_response"],
        "label": actual.get("owner_response_label"),
        "answered_at": actual.get("responded_at"),
        "decision_id": log.id,
    }


async def previous_answer(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> dict[str, Any] | None:
    """The newest answer given this week to a DIFFERENT action: history only, never shown as this action's answer."""
    earlier = [(a.get("responded_at") or "", d) for d in await _week_logs(db, org_id, briefing_id)
               if key_of_log(d) != key and (a := _valid(d)) is not None]
    if not earlier:
        return None
    _, log = max(earlier, key=lambda pair: pair[0])
    actual = log.actual if isinstance(log.actual, dict) else {}
    return {
        "response": actual["owner_response"],
        "label": actual.get("owner_response_label"),
        "answered_at": actual.get("responded_at"),
        "action_title": title_of(log),
        "decision_id": log.id,
    }
