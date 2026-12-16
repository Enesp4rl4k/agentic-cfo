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


async def _briefing_logs(db: AsyncSession, org_id: str) -> list[DecisionLog]:
    """The organisation's recent answers to a briefing's action, newest first (every week)."""
    recent = (
        await db.execute(
            select(DecisionLog)
            .where(DecisionLog.org_id == org_id)
            .order_by(DecisionLog.created_at.desc())
            .limit(200)
        )
    ).scalars()
    return [d for d in recent if isinstance(d.expected, dict) and d.expected.get("source") == "monday_briefing"]


async def _week_logs(db: AsyncSession, org_id: str, briefing_id: str) -> list[DecisionLog]:
    return [d for d in await _briefing_logs(db, org_id) if d.expected.get("briefing_id") == briefing_id]


def _newest(logs: list[DecisionLog]) -> DecisionLog | None:
    answered = [(a.get("responded_at") or "", d) for d in logs if (a := _valid(d)) is not None]
    return max(answered, key=lambda pair: pair[0])[1] if answered else None


async def earlier_week_log(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> DecisionLog | None:
    """The newest answer to THIS very action given in an EARLIER week (None when it was never answered before)."""
    return _newest([d for d in await _briefing_logs(db, org_id)
                    if d.expected.get("briefing_id") != briefing_id and key_of_log(d) == key])


async def existing_log(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> DecisionLog | None:
    """The one decision record of this action in this week, if it was answered (answering again changes it, it adds no row)."""
    return next((d for d in await _week_logs(db, org_id, briefing_id) if key_of_log(d) == key), None)


def same_answer(log: DecisionLog, response: str, note: str | None) -> bool:
    actual = log.actual if isinstance(log.actual, dict) else {}
    return actual.get("owner_response") == response and (actual.get("note") or None) == (note or None)


def _valid(log: DecisionLog) -> dict[str, Any] | None:
    actual = log.actual if isinstance(log.actual, dict) else None
    return actual if actual and actual.get("owner_response") in RESPONSES else None


def _shown(log: DecisionLog, **extra: Any) -> dict[str, Any]:
    actual = log.actual if isinstance(log.actual, dict) else {}
    return {
        "response": actual["owner_response"],
        "label": actual.get("owner_response_label"),
        "answered_at": actual.get("responded_at"),
        "week_start": log.expected.get("week_start"),
        "decision_id": log.id,
        **extra,
    }


async def current_answer(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> dict[str, Any] | None:
    """What the owner answered for THIS action, as the screen shows it; None when it was not answered.

    "Gerek yok" given to this same action in an earlier week still stands (`carried`): the owner said it is not needed,
    so it is not asked blindly again, and the owner can change it. "Yaptım" and "Ertele" do not carry over: the action is
    proposed again, so it is asked again (see `previous_answer`).
    """
    log = await existing_log(db, org_id, briefing_id, key)
    if log is not None and _valid(log) is not None:
        return _shown(log, carried=False)
    earlier = await earlier_week_log(db, org_id, briefing_id, key)
    if earlier is not None and (_valid(earlier) or {}).get("owner_response") == "dismissed":
        return _shown(earlier, carried=True)
    return None


async def previous_answer(db: AsyncSession, org_id: str, briefing_id: str, key: str) -> dict[str, Any] | None:
    """History only, never shown as this action's answer: the newest answer given to a DIFFERENT action this week, or
    to this same action in an earlier week (`same_action`: it is proposed again, so the owner is asked again)."""
    own = await existing_log(db, org_id, briefing_id, key)
    earlier = await earlier_week_log(db, org_id, briefing_id, key) if own is None or _valid(own) is None else None
    if earlier is not None and (_valid(earlier) or {}).get("owner_response") == "dismissed":
        earlier = None  # it stands as the answer itself (`current_answer`)
    others = [d for d in await _week_logs(db, org_id, briefing_id) if key_of_log(d) != key]
    log = _newest(others + ([earlier] if earlier is not None else []))
    if log is None:
        return None
    return _shown(log, action_title=title_of(log), same_action=log is earlier)
