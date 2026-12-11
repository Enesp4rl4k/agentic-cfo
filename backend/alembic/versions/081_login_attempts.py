"""Failed sign-in record: the counter behind the temporary lockout and the alerts.

* login_attempts   e-mail hash + IP + failed/succeeded + time; no password, no typed address

Revision ID: 081_login_attempts
Revises: 080_outbox_next_attempt
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "081_login_attempts"
down_revision = "080_outbox_next_attempt"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "login_attempts" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email_hash", sa.String(64), nullable=False),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("succeeded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_attempts_created_at", "login_attempts", ["created_at"])
    op.create_index("ix_login_attempts_email_created", "login_attempts", ["email_hash", "created_at"])
    op.create_index("ix_login_attempts_ip_created", "login_attempts", ["ip_address", "created_at"])


def downgrade() -> None:
    if "login_attempts" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("login_attempts")
