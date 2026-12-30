"""The work list across the companies a person belongs to (an accountant's, above all).

GET /api/v1/smmm/workload     one row per organisation the caller is a member of, with their role in it

A person may be the accountant of several small companies and act in one at a time; this is the list
that tells them where something waits (`services/accountant`). It reads memberships, so it answers the
same whichever organisation the caller is acting in, and it contains nothing of an organisation the
caller is not a member of. Counts and dates only (also for a read-only `viewer`, which is why the route is in
`viewer_scope.VIEWER_READ_ROUTES`): opening a company's data still means switching into it.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.database import get_db
from app.models.user import User
from app.services import accountant

router = APIRouter()


@router.get("/smmm/workload")
async def smmm_workload(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    return {"data": await accountant.workload(db, str(current_user.id)), "error": None}
