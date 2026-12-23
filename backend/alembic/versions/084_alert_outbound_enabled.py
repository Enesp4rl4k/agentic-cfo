"""Uyarı ayarları: "Giden uyarıları etkinleştir" gets its own column.

* alert_preferences.outbound_enabled   NOT NULL, TRUE for every existing row

The checkbox used to write `daily_digest_enabled`, which "Günlük özet" writes too. The old value is NOT
copied: nobody is silenced by this migration.

Revision ID: 084_alert_outbound_enabled
Revises: 083_customer_card
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "084_alert_outbound_enabled"
down_revision = "083_customer_card"
branch_labels = None
depends_on = None


def _cols(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "outbound_enabled" not in _cols("alert_preferences"):
        op.add_column(
            "alert_preferences",
            sa.Column("outbound_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        )


def downgrade() -> None:
    if "outbound_enabled" in _cols("alert_preferences"):
        op.drop_column("alert_preferences", "outbound_enabled")
