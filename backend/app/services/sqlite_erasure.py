"""Erase one organisation from the local SQLite files that are not the main database: the LangGraph checkpoints
(`checkpoint_data.erase_org_checkpoints_file`, which owns the thread ids) and the agent memory (development, the local pilot).

A plain DELETE leaves the bytes in free pages, and the file keeps them until something reuses the page: a person who
reads the file (or a copy of it) still finds customer names and amounts. So every erase here runs with
`PRAGMA secure_delete=ON` (deleted content is overwritten with zeros), then the WAL is folded back and the file is
rebuilt with VACUUM. PostgreSQL has its own transactional path (`checkpoint_data.erase_org_checkpoints`).

Layout of the files: the library's `SqliteSaver` keeps `checkpoints` and `writes` tables keyed by `thread_id`
(`<org_id>:<job_id>:<run_id>`, `checkpoint_data.thread_key`); `agent_memory` is keyed by `org_id`. A table that does
not exist is nothing to erase.
"""
from __future__ import annotations

import logging
import os

from sqlalchemy import column, create_engine, delete, inspect, table
from sqlalchemy.engine import Engine

from app.services.privacy.erasure_cleanup import require_ids

logger = logging.getLogger(__name__)

def scrub_file(engine: Engine) -> None:
    """Fold the WAL into the file and rebuild it, so no deleted page survives."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.exec_driver_sql("VACUUM")
        conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")


def open_engine(path: str) -> Engine:
    return create_engine(f"sqlite:///{path}", connect_args={"timeout": 15})


def erase_org_agent_memory_file(path: str, org_id: str) -> int:
    """Delete the organisation's rows from the agent-memory SQLite file and scrub the file. Returns rows deleted."""
    require_ids(org_id)
    if not path or path == ":memory:" or not os.path.isfile(path):
        return 0
    engine = open_engine(path)
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA secure_delete=ON")
            if not inspect(conn).has_table("agent_memory"):
                return 0
            t = table("agent_memory", column("org_id"))
            deleted = int(conn.execute(delete(t).where(t.c.org_id == org_id)).rowcount)
        scrub_file(engine)
        return deleted
    finally:
        engine.dispose()
