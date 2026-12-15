"""Tahsilat hatırlatması taslağı: a payment-reminder text the owner copies and sends THEMSELVES.

GET  /ledger/reminder-drafts/customers                         customers with receivables past their due date
GET  /ledger/open-items/{id}/reminder-draft?tone=              the draft for that item's customer, and what it rests on
POST /ledger/open-items/{id}/reminder-draft/prepared           "I copied / opened the draft": one owner statement

Nothing is sent and no model is asked: the text is a fixed template over the company's own records
(`services/reminder_draft.py`). Writers only (owner, admin, cfo, smmm); a viewer is refused 403 by the viewer
allowlist, and another company's item id is the same 404 as everywhere. See `services/reminder_customers.py`.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import ensure_tenant, require_writer
from app.api.auth import get_current_user
from app.api.contract import Envelope
from app.database import get_db
from app.models.open_item import OpenItem
from app.models.user import User
from app.services.reminder_customers import NothingToRemind, customers, draft_for, record_prepared

router = APIRouter()

Tone = Literal["nazik", "ikinci", "son"]


class PreparedRequest(BaseModel):
    tone: Tone
    action: Literal["copied", "mail_opened", "whatsapp_opened"]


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


@router.get("/ledger/reminder-drafts/customers", response_model=Envelope[list[dict[str, Any]]],
            dependencies=[Depends(require_writer)],
            responses={400: {"description": "The user has no organisation."}})
async def get_reminder_customers(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Customers whose receivables are past their due date, most late first; a promised day still ahead goes last."""
    return {"data": await customers(db, _org(user)), "error": None}


@router.get("/ledger/open-items/{item_id}/reminder-draft", response_model=Envelope[dict[str, Any]],
            dependencies=[Depends(require_writer)],
            responses={404: {"description": "No such open item in this organisation, or it names no customer."}})
async def get_reminder_draft(
    item_id: str, tone: Annotated[Tone, Query()] = "nazik",
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The draft text for the customer of this item, the records it is built from and what is unknown about them."""
    org_id = _org(user)
    await _load_owned(db, user, item_id)
    draft = await draft_for(db, org_id, item_id, tone)
    if draft is None:
        raise HTTPException(404, "Kayıt bulunamadı.")
    draft.pop("token", None)   # a retained identity key, not for the screen
    return {"data": draft, "error": None}


@router.post("/ledger/open-items/{item_id}/reminder-draft/prepared", response_model=Envelope[dict[str, Any]],
             dependencies=[Depends(require_writer)],
             responses={404: {"description": "No such open item in this organisation."},
                        409: {"description": "The customer has no receivable past its due date."}})
async def post_reminder_prepared(
    item_id: str, body: PreparedRequest,
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The owner says they copied the draft or opened it in their own mail or chat app. A statement, never a send."""
    org_id = _org(user)
    await _load_owned(db, user, item_id)
    try:
        saved = await record_prepared(db, org_id=org_id, user_id=str(user.id), item_id=item_id, tone=body.tone, action=body.action)
    except NothingToRemind as exc:
        await db.rollback()
        raise HTTPException(409, "Bu müşteride vadesi geçmiş alacak yok.") from exc
    await db.commit()
    return {"data": saved, "error": None}
