"""Geçen haftadan bu yana ne değişti (the /bu-hafta section).

GET /briefing/weekly-change   this week's picture beside the one the owner was last shown, with the record ids behind
                              every row (`app.services.weekly_change`). Read only; no verdict, no good or bad.

Open to every member `/bu-hafta` is open to. A read-only member (viewer) gets the figures and the records of the cash
and the open items it may already read there, but not the owner's statements (the promises) and not the decision
record: those rows come back as `restricted`.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import may_read_decision_kind, readable_decision_kinds
from app.api.auth import get_current_user
from app.database import get_db
from app.models.decision import DecisionKind
from app.models.user import User, UserRole
from app.services.acting_role import acting_role
from app.services.weekly_change import compute_weekly_change

router = APIRouter()


@router.get(
    "/briefing/weekly-change",
    summary="Geçen haftadan bu yana ne değişti",
    responses={400: {"description": "Hesabınız bir şirkete bağlı değil."}},
)
async def get_weekly_change(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The comparison for the current business week. `rows` is null when no picture of last week was kept."""
    if not user.org_id:
        raise HTTPException(400, "Hesabınız bir şirkete bağlı değil.")
    role = await acting_role(db, user)
    data = await compute_weekly_change(
        db, str(user.org_id),
        show_promises=may_read_decision_kind(role, DecisionKind.OWNER_STATEMENT.value),
        show_decisions=role != UserRole.VIEWER.value,  # /kararlar is closed to a read-only member
        decision_kinds=readable_decision_kinds(role),
    )
    return {"data": data, "error": None}
