"""Two spellings of one customer, as the owner said so (Müşteri kartı).

Only a VIEW rule: the card and the list combine the receivables of two customers the owner declared one. Nothing is
rewritten (no `open_items.counterparty`, no ledger row, no invoice key) and a later upload is read exactly as before,
unlike `counterparty_aliases`, which changes how uploads are read for a SUPPLIER. Each row is a pair; a customer's
group is every customer connected to it by active pairs. Revoking sets `revoked_at`; the row stays as the record of
what was once said. The decision behind each change is in `decisions` (kind `customer_link`).
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class CustomerLink(Base):
    __tablename__ = "customer_links"
    __table_args__ = (Index("ix_customer_links_org_active", "org_id", "revoked_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    org_id: Mapped[str] = mapped_column(String(36), nullable=False)
    token_a: Mapped[str] = mapped_column(String(16), nullable=False)
    token_b: Mapped[str] = mapped_column(String(16), nullable=False)
    # The two names as the owner saw them when confirming (erased with the organisation).
    name_a: Mapped[str | None] = mapped_column(String(300), nullable=True)
    name_b: Mapped[str | None] = mapped_column(String(300), nullable=True)
    decision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revoke_decision_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
