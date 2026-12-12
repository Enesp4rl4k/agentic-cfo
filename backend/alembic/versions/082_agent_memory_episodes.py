"""agent_memory_episodes: the agent memory table, created by a migration instead of at runtime.

`app/services/agent_memory.py` used to run `CREATE TABLE IF NOT EXISTS` when its first connection opened. The
application now connects as a DML-only role that cannot CREATE (docs/ops/runbook.md, §7), so the
owner's migration step creates the table. The statement is the memory store's own DDL, unchanged (`IF NOT EXISTS`: a
database that already has the table keeps it). The table stays outside the ORM metadata, as before.

Revision ID: 082_agent_memory_episodes
Revises: 081_login_attempts
"""
from __future__ import annotations

from alembic import op

revision = "082_agent_memory_episodes"
down_revision = "081_login_attempts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return  # SQLite keeps its own `agent_memory` table, created by the store
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_memory_episodes (
            id          TEXT PRIMARY KEY,
            org_id      TEXT NOT NULL,
            agent       TEXT NOT NULL,
            period      TEXT NOT NULL,
            summary     TEXT NOT NULL,
            narrative   TEXT NOT NULL DEFAULT '',
            confidence  REAL NOT NULL DEFAULT 1.0,
            job_id      TEXT NOT NULL DEFAULT '',
            tags        TEXT NOT NULL DEFAULT '[]',
            created_at  REAL NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_ame_org ON agent_memory_episodes(org_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_ame_agent ON agent_memory_episodes(org_id, agent)")


def downgrade() -> None:
    # Left in place: the table can hold agent memory the operator wants to keep, and the store recreates it anyway.
    pass
