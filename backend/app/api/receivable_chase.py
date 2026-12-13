"""The owner's "Aradım / hatırlattım" mark on an overdue receivable (Bu hafta).

GET    /ledger/receivable-chases           the marks that stand now (one request for the whole page)
PUT    /ledger/open-items/{id}/chase       the owner says they chased it (optional short note)
DELETE /ledger/open-items/{id}/chase       take the mark back

The mark is the owner's statement, kept in the decision record. It changes no amount and no expected date.
See `services/receivable_chase.py`.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import ensure_tenant, may_read_decision_kind, require_writer
from app.api.auth import get_current_user
from app.api.contract import Envelope
from app.database import get_db
from app.models.decision import DecisionKind
from app.models.open_item import OpenItem
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.receivable_chase import (
    MAX_NOTE_CHARS,
    ChaseRefused,
    business_day,
    mark_chased,
    standing_chases,
    withdraw_chase,
)

router = APIRouter()


class ChaseRequest(BaseModel):
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)


class ChaseMarkOut(BaseModel):
    open_item_id: str
    chased_on: str
    note: str | None


class ChasesOut(BaseModel):
    can_mark: bool
    marks: list[ChaseMarkOut]


def _org(user: User) -> str:
    if not user.org_id:
        raise HTTPException(400, "Bu işlem için bir şirket gerekli.")
    return str(user.org_id)


async def _load_owned(db: AsyncSession, user: User, item_id: str) -> OpenItem:
    item = await db.get(OpenItem, item_id)
    if item is None:
        raise HTTPException(404, "Kayıt bulunamadı.")
    ensure_tenant(user, org_id=item.org_id)
    return item


@router.get("/ledger/receivable-chases", response_model=Envelope[ChasesOut],
            responses={400: {"description": "The user has no organisation."}})
async def get_receivable_chases(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The owner's chase marks that stand now. Only those who may read owner statements see them."""
    org_id = _org(user)
    role = await acting_role(db, user)
    if not may_read_decision_kind(role, DecisionKind.OWNER_STATEMENT.value):
        return {"data": {"can_mark": False, "marks": []}, "error": None}
    return {"data": {"can_mark": True, "marks": await standing_chases(db, org_id)}, "error": None}


@router.put(
    "/ledger/open-items/{item_id}/chase",
    dependencies=[Depends(require_writer)],
    response_model=Envelope[ChaseMarkOut],
    responses={404: {"description": "No such open item in this organisation."},
               409: {"description": "Not an open receivable, or the mark changed meanwhile."}},
)
async def put_chase(
    item_id: str, body: ChaseRequest,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The owner says they chased this receivable. A statement, never a payment."""
    _org(user)
    item = await _load_owned(db, user, item_id)
    try:
        decision = await mark_chased(db, user_id=str(user.id), item=item, note=body.note)
        await db.commit()
    except ChaseRefused as exc:
        await db.rollback()
        raise HTTPException(409, exc.detail) from exc
    except IntegrityError as exc:   # two answers at once: the second finds the line already extended
        await db.rollback()
        raise HTTPException(409, "İşaret az önce değişti; sayfayı yenileyip yeniden deneyin.") from exc
    return {"data": {"open_item_id": item_id, "chased_on": business_day(decision),
                     "note": decision.reason}, "error": None}


@router.delete(
    "/ledger/open-items/{item_id}/chase",
    dependencies=[Depends(require_writer)],
    responses={404: {"description": "No such open item in this organisation."},
               409: {"description": "There is no standing mark, or it changed meanwhile."}},
)
async def delete_chase(
    item_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Take the chase mark back."""
    _org(user)
    item = await _load_owned(db, user, item_id)
    try:
        await withdraw_chase(db, user_id=str(user.id), item=item)
        await db.commit()
    except ChaseRefused as exc:
        await db.rollback()
        raise HTTPException(409, exc.detail) from exc
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "İşaret az önce değişti; sayfayı yenileyip yeniden deneyin.") from exc
    return {"data": {"open_item_id": item_id}, "error": None}
