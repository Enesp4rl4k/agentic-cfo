"""What the bank data later shows about the weekly-briefing decisions. Read-only.

GET /decision-outcomes   the caller's organisation's briefing decisions, newest first, each with its outcome

Same read class as `GET /decisions` (`require_writer`: owner, admin, cfo, smmm; viewer and analyst get 403; a caller without an organisation is
refused here, since an org-less caller has no bank data to compare with). The outcome is `services/decision_outcome`:
expected vs. confirmed bank matches per currency, never a cause and never a success flag; the owner's answer is
returned apart, as a statement.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import require_writer
from app.database import get_db
from app.models.user import User
from app.services.decision_outcome import briefing_outcomes

router = APIRouter()


@router.get("/decision-outcomes")
async def list_decision_outcomes(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_writer),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not current_user.org_id:
        raise HTTPException(status_code=403, detail="Bu görünüm için bir şirkete bağlı olmak gerekir.")
    rows, total = await briefing_outcomes(db, str(current_user.org_id), limit=limit, offset=offset)
    return {"data": rows, "error": None, "meta": {"total": total, "limit": limit, "offset": offset}}
