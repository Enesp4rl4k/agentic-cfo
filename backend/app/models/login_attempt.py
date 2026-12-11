"""LoginAttempt: one row per failed sign-in (and a reset marker per success that cleared failures).

Written by `app.services.login_guard`. It holds no password and no typed e-mail: `email_hash` is the SHA-256 of
the lower-cased address (so an address typed into the wrong field, or a password pasted into the e-mail box, is
never kept), and `ip_address` is the client address. Rows older than a day are deleted as new ones are written.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("ix_login_attempts_email_created", "email_hash", "created_at"),
        Index("ix_login_attempts_ip_created", "ip_address", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    # False = a failed sign-in; True = a successful one that ended a run of failures (the counter's reset point).
    succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
