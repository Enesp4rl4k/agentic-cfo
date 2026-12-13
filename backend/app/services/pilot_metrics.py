"""What the pilot companies' owners answered to the Monday briefing's action: one set of counts for the operator.

The only recommendation answer the product records is the owner's reply to the briefing (`record_briefing_response`:
"Yaptım" / "Ertele" / "Gerek Yok", one `DecisionLog` row per briefing). So this counts those answers, across all
companies, and nothing else: no company is named and no figure of a company is returned, only totals. How many
briefings were never answered is not recorded anywhere, so no "response rate" is computed here.

"Yaptım" is the owner's own word until a bank line confirms it (see `OWNER_STATED_DONE_LABEL`), hence `adopted_*`
means "the owner said they did it". No amounts are summed: each company's amounts are in its own currency.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision_log import DecisionLog

_TOPIC_PREFIX = "Pazartesi Bülteni:"
_ANSWERS = {"briefing_done": "adopted", "briefing_deferred": "deferred", "briefing_dismissed": "dismissed"}


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


async def briefing_answers(db: AsyncSession) -> dict[str, Any]:
    """Totals of the owners' answers to the Monday briefing, platform-wide (operator view)."""
    rows = (
        await db.execute(
            select(DecisionLog.org_id, DecisionLog.chosen_option_id).where(
                DecisionLog.topic.startswith(_TOPIC_PREFIX, autoescape=True),
                DecisionLog.chosen_option_id.in_(list(_ANSWERS)),
            )
        )
    ).all()
    counts = {"adopted": 0, "deferred": 0, "dismissed": 0}
    organisations: set[str] = set()
    for org_id, option in rows:
        counts[_ANSWERS[option]] += 1
        if org_id:
            organisations.add(org_id)
    answered = sum(counts.values())
    return {
        "answered_count": answered,
        "organisations_answering": len(organisations),
        "adopted_count": counts["adopted"],
        "deferred_count": counts["deferred"],
        "dismissed_count": counts["dismissed"],
        "adoption_rate_pct": _pct(counts["adopted"], answered),
        "dismissal_rate_pct": _pct(counts["dismissed"], answered),
    }
