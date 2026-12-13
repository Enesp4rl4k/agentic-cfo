"""Çek ve senetler: what the owner says they hold or have given, next to what the bank shows.

GET  /cek-senet                list: open ones, and those a confirmed bank movement closed in the last 90 days
POST /cek-senet                the owner enters one (a writer; kept as the owner's statement)
POST /cek-senet/{id}/iptal     the owner cancels one of their entries, with a reason (append-only record)

See `services/cek_senet.py`. The cash radar already reads these items; this adds no forecast.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import WRITER_ROLES, ensure_tenant, require_writer
from app.api.auth import get_current_user
from app.api.contract import Envelope
from app.core.clock import business_today
from app.database import get_db
from app.models.open_item import OpenItem
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.cek_senet import (
    MAX_REASON,
    MAX_TEXT,
    EntryRefused,
    cancel_entry,
    create_entry,
    list_view,
)
from app.services.decisions import DecisionError

router = APIRouter()


class EntryRequest(BaseModel):
    instrument: Literal["cheque", "promissory_note"]
    direction: Literal["receivable", "payable"]
    counterparty: str = Field(min_length=1, max_length=300)
    amount_cents: int = Field(gt=0, le=10**13)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    due_date: date
    bank: str | None = Field(default=None, max_length=MAX_TEXT)
    number: str | None = Field(default=None, max_length=MAX_TEXT)
    note: str | None = Field(default=None, max_length=MAX_TEXT)


class CancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=MAX_REASON)


class InstrumentOut(BaseModel):
    id: str
    instrument: str
    direction: str
    counterparty: str | None
    description: str | None
    amount_cents: int
    currency: str
    due_date: str | None
    status: str
    group: str
    matched_on: str | None
    has_proposed_match: bool
    owner_stated: bool
    cancellable: bool


class TotalOut(BaseModel):
    direction: str
    currency: str
    count: int
    amount_cents: int


class CekSenetOut(BaseModel):
    today: str
    can_edit: bool
    items: list[InstrumentOut]
    totals: list[TotalOut]


class EntryOut(BaseModel):
    id: str


def _org(user: User) -> str:
    if not user.org_id:
        raise HTTPException(400, "Bu işlem için bir şirket gerekli.")
    return str(user.org_id)


@router.get("/cek-senet", response_model=Envelope[CekSenetOut],
            responses={400: {"description": "The user has no organisation."}})
async def get_cek_senet(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The company's cheques and notes with their status from data only. Any member may read."""
    org_id = _org(user)
    role = await acting_role(db, user)
    view = await list_view(db, org_id, business_today())
    return {"data": {**view, "can_edit": role in WRITER_ROLES}, "error": None}


@router.post(
    "/cek-senet",
    dependencies=[Depends(require_writer)],
    response_model=Envelope[EntryOut],
    responses={400: {"description": "The user has no organisation."}, 422: {"description": "The entry is not valid."}},
)
async def post_cek_senet(
    body: EntryRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The owner enters a cheque or note. Kept as the owner's statement; the bank has not been consulted."""
    org_id = _org(user)
    try:
        item = await create_entry(
            db, org_id=org_id, user_id=str(user.id), instrument=body.instrument, direction=body.direction,
            counterparty=body.counterparty, amount_cents=body.amount_cents, currency=body.currency,
            due_date=body.due_date, today=business_today(), bank=body.bank, number=body.number, note=body.note,
        )
        await db.commit()
    except EntryRefused as exc:
        await db.rollback()
        raise HTTPException(422, exc.detail) from exc
    return {"data": {"id": item.id}, "error": None}


@router.post(
    "/cek-senet/{item_id}/iptal",
    dependencies=[Depends(require_writer)],
    response_model=Envelope[EntryOut],
    responses={404: {"description": "No such entry in this organisation."},
               409: {"description": "Not cancellable, or it changed meanwhile."}},
)
async def post_cek_senet_cancel(
    item_id: str, body: CancelRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Cancel an entry with a reason. The record keeps what it was and why it was cancelled."""
    _org(user)
    item = await db.get(OpenItem, item_id)
    if item is None:
        raise HTTPException(404, "Kayıt bulunamadı.")
    ensure_tenant(user, org_id=item.org_id)
    try:
        await cancel_entry(db, user_id=str(user.id), item=item, reason=body.reason)
        await db.commit()
    except EntryRefused as exc:
        await db.rollback()
        raise HTTPException(409, exc.detail) from exc
    except (IntegrityError, DecisionError) as exc:   # two answers at once
        await db.rollback()
        raise HTTPException(409, "Kayıt az önce değişti; sayfayı yenileyip yeniden deneyin.") from exc
    return {"data": {"id": item_id}, "error": None}
