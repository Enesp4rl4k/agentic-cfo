"""Müşteri kartı: one page per customer, built from the receivables the company already holds.

GET    /ledger/customers                       the list (open total per currency, oldest overdue day, last promise, last reminder)
GET    /ledger/customers/{key}                 the card; `key` is a customer key from the list or ANY open item id of the customer
PUT    /ledger/customers/{key}/contact         the contact details the owner types in (e-mail, phone, person, note)
DELETE /ledger/customers/{key}/contact         delete them
POST   /ledger/customers/{key}/same-as         the owner says another customer is the same one (a decision; reversible)
DELETE /ledger/customers/links/{link_id}       take that back

Reads: owner, admin, cfo, smmm (as the reminder drafts and the owner's statements they show). Contact details and
the same-customer mark change who a reminder is addressed to and how the books are read: owner, admin and cfo. The
accountant (`smmm`) reads the card but does not edit it: contact details are personal data of the company's customers,
the accountant is an outside professional, and a reminder goes out in the owner's name. A viewer and an analyst are
refused 403 by the allowlist and the writer guard; another company's key or item id is the same 404 as everywhere.
See `services/customer_card.py`.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import (
    NOT_FOUND,
    OWN_BOOKS_ROLES,
    ensure_tenant,
    readable_decision_kinds,
    require_writer,
)
from app.api.auth import get_current_user, require_role
from app.api.contract import Envelope
from app.core.contact_details import MAX_EMAIL_CHARS, MAX_NAME_CHARS, MAX_NOTE_CHARS, ContactInvalid
from app.core.invoice_identity import party_token
from app.database import get_db
from app.models.customer_link import CustomerLink
from app.models.open_item import OpenItem
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.customer_card import customer_card
from app.services.customer_contacts import contact_view, delete_contact, save_contact
from app.services.customer_groups import (
    Customer,
    LinkRefused,
    active_links,
    build_customers,
    customer_of_token,
    is_token,
    link_customers,
    load_receivables,
    unlink_customers,
)
from app.services.customer_list import customer_list

router = APIRouter()
own_books = require_role(*sorted(OWN_BOOKS_ROLES))
Key = Annotated[str, Path(max_length=64)]


class ContactBody(BaseModel):
    email: str | None = Field(default=None, max_length=MAX_EMAIL_CHARS + 50)
    phone: str | None = Field(default=None, max_length=60)
    contact_person: str | None = Field(default=None, max_length=MAX_NAME_CHARS + 50)
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS + 100)


class SameAsBody(BaseModel):
    other_key: str = Field(max_length=64)
    confirm: Literal[True]   # the caller states it has shown the person what the mark does


def _org(user: User) -> str:
    if not user.org_id:
        raise HTTPException(400, "Bu işlem için bir şirket gerekli.")
    return str(user.org_id)


async def _everyone(db: AsyncSession, org_id: str) -> tuple[dict[str, Customer], bool]:
    items, truncated = await load_receivables(db, org_id)
    return build_customers(org_id, items, await active_links(db, org_id)), truncated


async def _load_owned(db: AsyncSession, user: User, key: str) -> tuple[Customer, dict[str, Customer], bool]:
    """The customer `key` names (a customer key, or an open item id of the customer), and everyone else; 404 if it is
    not this organisation's. An item of another company is the same 404 as a key that matches nothing."""
    org_id = _org(user)
    token = key if is_token(key) else None
    if token is None:
        item = await db.get(OpenItem, key)
        if item is None:
            raise HTTPException(404, NOT_FOUND)
        ensure_tenant(user, org_id=item.org_id)
        token = party_token(org_id, item.counterparty) if item.direction == "receivable" else None
    customers, truncated = await _everyone(db, org_id)
    customer = customer_of_token(customers, token) if token else None
    if customer is None:
        raise HTTPException(404, NOT_FOUND)
    return customer, customers, truncated


def _invalid(exc: ContactInvalid) -> HTTPException:
    return HTTPException(422, {"code": exc.code, "message": exc.detail})


@router.get("/ledger/customers", response_model=Envelope[dict[str, Any]], dependencies=[Depends(require_writer)],
            responses={400: {"description": "The user has no organisation."}})
async def get_customers(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Every customer of the company, one line each, with the facts the owner acts on. No score, no ranking."""
    org_id = _org(user)
    customers, truncated = await _everyone(db, org_id)
    return {"data": {"customers": await customer_list(db, org_id, customers), "truncated": truncated}, "error": None}


@router.get("/ledger/customers/{key}", response_model=Envelope[dict[str, Any]], dependencies=[Depends(require_writer)],
            responses={404: {"description": "No such customer in this organisation."}})
async def get_customer(key: Key, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """The card: open receivables, collected ones, promises, drafts prepared, decisions, measured payment facts."""
    customer, customers, truncated = await _load_owned(db, user, key)
    role = await acting_role(db, user)
    card = await customer_card(
        db, _org(user), customer, customers, can_edit=role in OWN_BOOKS_ROLES,
        readable_kinds=readable_decision_kinds(role), truncated=truncated,
    )
    return {"data": card, "error": None}


@router.put("/ledger/customers/{key}/contact", response_model=Envelope[dict[str, Any]], dependencies=[Depends(own_books)],
            responses={404: {"description": "No such customer in this organisation."},
                       422: {"description": "An e-mail address or phone number that cannot be used."}})
async def put_contact(
    key: Key, body: ContactBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Store the contact details (all optional; all empty deletes them). The values are not copied into any decision."""
    customer, _, _ = await _load_owned(db, user, key)
    org_id = _org(user)
    try:
        await save_contact(
            db, org_id=org_id, user_id=str(user.id), key=customer.key, tokens=customer.tokens, name=customer.name,
            email=body.email, phone=body.phone, contact_person=body.contact_person, note=body.note,
        )
        await db.commit()
    except ContactInvalid as exc:
        await db.rollback()
        raise _invalid(exc) from exc
    except IntegrityError as exc:   # two saves at once for a customer with no row yet
        await db.rollback()
        raise HTTPException(409, "İletişim bilgisi az önce değişti; sayfayı yenileyip yeniden deneyin.") from exc
    return {"data": await contact_view(db, org_id, customer.tokens), "error": None}


@router.delete("/ledger/customers/{key}/contact", response_model=Envelope[dict[str, Any]], dependencies=[Depends(own_books)],
               responses={404: {"description": "No such customer in this organisation."}})
async def remove_contact(key: Key, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Delete the contact details of the customer (every spelling the owner declared the same)."""
    customer, _, _ = await _load_owned(db, user, key)
    removed = await delete_contact(db, org_id=_org(user), tokens=customer.tokens)
    await db.commit()
    return {"data": {"removed": removed}, "error": None}


@router.post("/ledger/customers/{key}/same-as", response_model=Envelope[dict[str, Any]], dependencies=[Depends(own_books)],
             responses={404: {"description": "No such customer in this organisation."},
                        409: {"description": "They are already one customer."}})
async def post_same_as(
    key: Key, body: SameAsBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The owner says these two customers are one. Combines their rows on the card and the list; rewrites nothing."""
    customer, customers, _ = await _load_owned(db, user, key)
    other = customer_of_token(customers, body.other_key) if is_token(body.other_key) else None
    if other is None:
        raise HTTPException(404, NOT_FOUND)
    try:
        link = await link_customers(db, user_id=str(user.id), org_id=_org(user), one=customer, other=other)
        await db.commit()
    except LinkRefused as exc:
        await db.rollback()
        raise HTTPException(409, exc.detail) from exc
    return {"data": {"id": link.id, "key": min(customer.key, other.key)}, "error": None}


@router.delete("/ledger/customers/links/{link_id}", response_model=Envelope[dict[str, Any]], dependencies=[Depends(own_books)],
               responses={404: {"description": "No such link in this organisation."},
                          409: {"description": "Already taken back."}})
async def delete_link(link_id: Key, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Take a same-customer mark back: the two customers are separate again; the row and its decision stay."""
    link = await db.get(CustomerLink, link_id)
    if link is None:
        raise HTTPException(404, NOT_FOUND)
    ensure_tenant(user, org_id=link.org_id)
    try:
        await unlink_customers(db, user_id=str(user.id), link=link)
        await db.commit()
    except LinkRefused as exc:
        await db.rollback()
        raise HTTPException(409, exc.detail) from exc
    return {"data": {"id": link.id}, "error": None}
