"""Haftalık özet çıktısı (the /bu-hafta print view): the record that a summary was prepared.

POST /weekly-summary/prepared   record one preparation (who, when, which sections were on it and which were left out)
GET  /weekly-summary/prepared   the newest preparations of the company ("Hazırlanan özetler")

The sheet is made in the browser from the figures `/bu-hafta` shows; this route draws no figure and sends nothing.
Recording is a writer's act (owner, admin, cfo, smmm); a read-only member prints what they may see without a record,
and the sheet says so. Reading the list follows the decision record's own rule for the kind (`DECISION_READ`).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import may_read_decision_kind, require_writer
from app.api.auth import get_current_user
from app.api.contract import Envelope
from app.database import get_db
from app.models.decision import DecisionKind
from app.models.user import User
from app.services import weekly_summary as svc
from app.services.acting_role import acting_role

router = APIRouter()


class PrepareRequest(BaseModel):
    included: list[str] = Field(max_length=len(svc.SECTION_IDS))
    hidden: list[str] = Field(max_length=len(svc.SECTION_IDS))
    names_hidden: bool = False  # the sheet was printed with customer and supplier names replaced by placeholders


class PreparedOut(BaseModel):
    id: str
    prepared_at: str
    included: list[str]
    hidden: list[str]
    names_hidden: bool = False


class PreparedRow(PreparedOut):
    prepared_by: str | None


class PreparedList(BaseModel):
    can_read: bool
    rows: list[PreparedRow]


def _org(user: User) -> str:
    if not user.org_id:
        raise HTTPException(400, "Bu işlem için bir şirket gerekli.")
    return str(user.org_id)


@router.post(
    "/weekly-summary/prepared", response_model=Envelope[PreparedOut],
    responses={400: {"description": "No organisation."}, 422: {"description": "A section the sheet does not have."}},
)
async def prepare_summary(
    body: PrepareRequest, user: User = Depends(require_writer), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Record that this person prepared the week's summary with these sections. Nothing is sent."""
    org_id = _org(user)
    role = await acting_role(db, user) or ""
    try:
        data = await svc.prepare(db, user=user, org_id=org_id, role=role, included=body.included, hidden=body.hidden,
                               names_hidden=body.names_hidden)
    except svc.SummaryRefused as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"data": data, "error": None}


@router.get("/weekly-summary/prepared", response_model=Envelope[PreparedList], responses={400: {"description": "No organisation."}})
async def list_prepared(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The company's newest preparations; empty with `can_read` false for a role that may not read the kind."""
    org_id = _org(user)
    role = await acting_role(db, user)
    if not may_read_decision_kind(role, DecisionKind.SUMMARY_PREPARED.value):
        return {"data": {"can_read": False, "rows": []}, "error": None}
    return {"data": {"can_read": True, "rows": await svc.list_prepared(db, org_id)}, "error": None}
