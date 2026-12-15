"""How to reach a customer, as the owner typed it in (Müşteri kartı).

One row per organisation and customer. The customer is the key the receivables already group by
(`invoice_identity.party_token`: a hash of the tax number or of the normalised name, salted with the organisation),
so a customer spelled two ways in two files has one row. Every column is optional and nothing is read from a
document: this is personal data (KVKK) the owner chose to keep, kept minimal, tenant scoped, deleted with the
organisation by the generic erasure (it has an `org_id`) and exported with the organisation's data.

The values are never copied into the append-only decision record; who changed them last and when are on the row.
`phone` holds digits with the country code and no plus ("905321234567"), the form a wa.me link takes.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class CustomerContact(Base):
    __tablename__ = "customer_contacts"
    __table_args__ = (UniqueConstraint("org_id", "party_token", name="uq_customer_contacts_org_token"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    party_token: Mapped[str] = mapped_column(String(16), nullable=False)
    # The name as the owner saw it when saving, so the row can be read without the receivables.
    display_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    contact_person: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    # No foreign key: erasing a person must not be blocked by, or cascade into, what they once typed.
    updated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
