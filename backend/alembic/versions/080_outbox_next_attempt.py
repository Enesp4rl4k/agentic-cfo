"""Outbox retry backoff: the moment a failed message may be tried again.

* outbox_messages.next_attempt_at   null = due now; set after a failed attempt

Revision ID: 080_outbox_next_attempt
Revises: 079_llm_egress_audit
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "080_outbox_next_attempt"
down_revision = "079_llm_egress_audit"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "next_attempt_at" not in _cols("outbox_messages"):
        op.add_column("outbox_messages", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    if "next_attempt_at" in _cols("outbox_messages"):
        op.drop_column("outbox_messages", "next_attempt_at")
