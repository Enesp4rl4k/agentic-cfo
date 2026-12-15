"""The customer's contact details the owner typed in: read, write, delete (Müşteri kartı).

Personal data (KVKK): optional, minimal, tenant scoped, and kept apart from the decision record (the values are never
copied into it; who changed them last and when are on the row). A customer is the group of `customer_groups`, so the
details entered under one spelling are found from every spelling the owner declared the same. When two members of a
group each hold a row, the most recently changed one is used and the card says another exists.

Nothing here sends anything: the details only fill a recipient into the links of the reminder draft.
"""
from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.contact_details import (
    MAX_NAME_CHARS,
    MAX_NOTE_CHARS,
    clean_email,
    clean_phone,
    clean_text,
    phone_shown,
)
from app.models.customer_contact import CustomerContact
from app.models.user import User


async def rows_for(db: AsyncSession, org_id: str, tokens: Collection[str]) -> list[CustomerContact]:
    """The contact rows held under any of these tokens, most recently changed first."""
    if not tokens:
        return []
    found = await db.execute(
        select(CustomerContact).where(CustomerContact.org_id == org_id, CustomerContact.party_token.in_(sorted(tokens)))
        .order_by(CustomerContact.updated_at.desc(), CustomerContact.id)
    )
    return list(found.scalars())


async def held_tokens(db: AsyncSession, org_id: str) -> set[str]:
    """The customer tokens that have a contact row (for the list's "has contact details" fact; no value is read)."""
    found = await db.execute(select(CustomerContact.party_token).where(CustomerContact.org_id == org_id))
    return set(found.scalars())


async def contact_view(db: AsyncSession, org_id: str, tokens: Collection[str]) -> dict[str, Any]:
    """What the card and the reminder dialog show: the details, how the phone is used, who changed them and when."""
    rows = await rows_for(db, org_id, tokens)
    if not rows:
        return {"held": False, "email": None, "phone": None, "phone_display": None, "contact_person": None,
                "note": None, "updated_at": None, "updated_by": None, "other_rows": 0}
    row = rows[0]
    who = (await db.execute(select(User.full_name).where(User.id == row.updated_by))).scalar_one_or_none() if row.updated_by else None
    shown = phone_shown(row.phone)
    return {
        "held": True, "email": row.email, "phone": row.phone, "phone_display": shown.display if shown else None,
        "contact_person": row.contact_person, "note": row.note,
        "updated_at": (row.updated_at if row.updated_at.tzinfo else row.updated_at.replace(tzinfo=UTC)).isoformat(),
        "updated_by": who, "other_rows": len(rows) - 1,
    }


async def save_contact(
    db: AsyncSession, *, org_id: str, user_id: str, key: str, tokens: Collection[str], name: str,
    email: str | None, phone: str | None, contact_person: str | None, note: str | None,
) -> CustomerContact | None:
    """Replace the contact details of the customer. Every field is optional; all four empty deletes the row.
    Raises `ContactInvalid` (nothing written) for an address or number that cannot be used. Commits nothing."""
    values = {
        "email": clean_email(email), "phone": clean_phone(phone),
        "contact_person": clean_text(contact_person, MAX_NAME_CHARS, "contact_person"),
        "note": clean_text(note, MAX_NOTE_CHARS, "note"),
    }
    rows = await rows_for(db, org_id, tokens)
    if not any(values.values()):
        for row in rows:
            await db.delete(row)
        return None
    row = rows[0] if rows else CustomerContact(org_id=org_id, party_token=key, created_at=datetime.now(UTC))
    row.display_name = name[:300]
    for column, value in values.items():
        setattr(row, column, value)
    row.updated_by, row.updated_at = user_id, datetime.now(UTC)
    db.add(row)
    await db.flush()
    return row


async def delete_contact(db: AsyncSession, *, org_id: str, tokens: Collection[str]) -> int:
    """Delete every contact row of the customer's group. The number of rows removed."""
    rows = await rows_for(db, org_id, tokens)
    for row in rows:
        await db.delete(row)
    return len(rows)
