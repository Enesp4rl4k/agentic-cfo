"""Keeps the CEO analysis a user ran, where the CEO page reads it back after a reload."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.ceo.from_context import result_of
from app.agents.ceo.state import CEOState
from app.api.access import WRITER_ROLES
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.context_persist import persist_agent_completion

logger = logging.getLogger(__name__)

NO_COMPANY = "no_company"
READ_ONLY = "read_only"
HELD = "held_for_review"
FAILED = "failed"


async def keep_ceo_result(db: AsyncSession, user: User, state: CEOState, job_id: str) -> dict[str, Any]:
    """Write the run into the company record through the confidence gate, as every role's result is written.

    Answers what the page has to say: `stored`, and when it is not, why (`not_stored_reason`). A result the gate holds
    waits in the owner's queue instead. A read-only member still gets the analysis but does not replace the company's.
    """
    def said(reason: str | None) -> dict[str, Any]:
        return {"stored": reason is None, "not_stored_reason": reason}

    if not user.org_id:
        return said(NO_COMPANY)
    if await acting_role(db, user) not in WRITER_ROLES:
        return said(READ_ONLY)
    org_id = str(user.org_id)
    payload = {
        **result_of(state),
        "okr_status": state.get("okr_status"),
        "sources": "analysis",
        "logs": state.get("logs") or [],
        "min_confidence": state.get("min_confidence"),
        "error": state.get("error"),
    }
    try:
        gate = await persist_agent_completion(org_id, "ceo", payload, db, job_id=job_id, trigger_auto_chain=False)
        if gate["awaiting_review"]:
            return {**said(HELD), "awaiting_review": True}   # the gate's word, over the run's own flag
        from app.services.company_context import get_company_context

        # The writer logs a failed save and returns: read it back before telling the user it is kept.
        kept = (await get_company_context(org_id, db)).last_ceo_result or {}
        return said(None if kept.get("board_deck") == payload["board_deck"] else FAILED)
    except SQLAlchemyError:
        await db.rollback()
        logger.exception("CEO analysis could not be stored org=%s job=%s", org_id, job_id)
        return said(FAILED)
