"""Billing tables that exist as migration 014 created them and that the code reaches with SQL.

They have models for ONE reason: the erasure, the write guard and the personal-data registry derive "the organisation's
tables" from `Base.metadata` (`org_erasure.derive_scope`), so a table without a model was invisible to all three and its
rows outlived the organisation (review of #166). The columns, types, defaults and indexes are exactly migration 014's:
no schema change, the Alembic drift check stays as it was. `usage_meter` still writes and reads them with SQL.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)  # the application clock (app/core/clock.py), next to the database's own server default


class UsageEvent(Base):
    """One billable action (upload, agent run, connector sync) of an organisation; counts only, no content."""

    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_events_org_resource_month", "org_id", "resource", "recorded_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # UUID hex, no dashes
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(50), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow,
                                                  server_default=text("CURRENT_TIMESTAMP"))


class BillingSubscription(Base):
    """An organisation's plan (the usage meter reads `plan` where `status` is 'active'); Stripe ids are pseudonyms."""

    __tablename__ = "billing_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, index=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    plan: Mapped[str] = mapped_column(String(20), nullable=False, server_default="free")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow,
                                                 server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow,
                                                 server_default=text("CURRENT_TIMESTAMP"))
