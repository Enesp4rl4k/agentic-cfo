"""Müşteri kartı: the customer's contact details the owner typed in, and the "same customer" pairs.

Two new tables, nothing existing changes; downgrade drops both. See app/models/customer_contact.py and
app/models/customer_link.py. Idempotent in both directions, like the migrations before it, so a half-applied
upgrade can be run again and SQLite and PostgreSQL behave the same.

Revision ID: 083_customer_card
Revises: 082_agent_memory_episodes
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "083_customer_card"
down_revision = "082_agent_memory_episodes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "customer_contacts" not in tables:
        op.create_table(
            "customer_contacts",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("org_id", sa.String(36), nullable=False),
            sa.Column("party_token", sa.String(16), nullable=False),
            sa.Column("display_name", sa.String(300), nullable=True),
            sa.Column("email", sa.String(254), nullable=True),
            sa.Column("phone", sa.String(20), nullable=True),
            sa.Column("contact_person", sa.String(120), nullable=True),
            sa.Column("note", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_by", sa.String(36), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("org_id", "party_token", name="uq_customer_contacts_org_token"),
        )
        op.create_index("ix_customer_contacts_org_id", "customer_contacts", ["org_id"])
    if "customer_links" not in tables:
        op.create_table(
            "customer_links",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("org_id", sa.String(36), nullable=False),
            sa.Column("token_a", sa.String(16), nullable=False),
            sa.Column("token_b", sa.String(16), nullable=False),
            sa.Column("name_a", sa.String(300), nullable=True),
            sa.Column("name_b", sa.String(300), nullable=True),
            sa.Column("decision_id", sa.String(36), nullable=True),
            sa.Column("created_by", sa.String(36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_by", sa.String(36), nullable=True),
            sa.Column("revoke_decision_id", sa.String(36), nullable=True),
        )
        op.create_index("ix_customer_links_org_active", "customer_links", ["org_id", "revoked_at"])


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "customer_links" in tables:
        op.drop_table("customer_links")
    if "customer_contacts" in tables:
        op.drop_table("customer_contacts")
