"""One question, asked of any schema: is every table that points at an organisation in the erasure inventory?

The inventory is what the erasure plan, the final sweep, the write guard, the retention registry and the KVKK document
all derive from (`Base.metadata` through `org_erasure.derive_scope`). A table that exists only as a migration is not in
it, so its rows outlive their organisation: that is how `usage_events` and `temporal_analysis_events` slipped through
(review of #166). This module compares the tables of a SCHEMA (the migrations' own, or a migrated database's) with the
inventory, so the next such table fails by name instead of being found by a reviewer.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

# A column that names an organisation: org_id, client_org_id, organisation_id, organization_id, tenant_id.
ORG_COLUMN = re.compile(r"(?:^|_)org(?:ani[sz]ation)?_id$|^tenant_id$")

# Org-referencing tables created OUTSIDE the migrations and the ORM, each handled by named code (and a registry store).
OUTSIDE_THE_ORM: dict[str, str] = {
    "agent_memory_episodes": "created by the agent-memory backend; erased by privacy.ephemeral (registry store `agent_memory`)",
    "agent_memory": "the same store on SQLite (development); erased by privacy.ephemeral",
}


def org_columns(columns: Iterable[str]) -> list[str]:
    return [c for c in columns if ORG_COLUMN.search(c)]


def inventory() -> dict[str, set[str]]:
    """The tables each inventory knows, by name."""
    import app.models  # noqa: F401  (every table registered)
    from app.database import Base
    from app.services import org_erasure
    from app.services.privacy import write_guard
    from app.services.privacy.registry_tables import NO_PERSONAL_DATA, TABLES

    return {
        "the erasure plan (org_erasure.derive_scope / SPECIAL_TABLES / BOOKKEEPING_TABLES)":
            set(org_erasure.derive_scope()) | set(org_erasure.SPECIAL_TABLES) | set(org_erasure.BOOKKEEPING_TABLES),
        "the write guard (write_guard.covered_tables)": set(write_guard.covered_tables())
        | set(org_erasure.SPECIAL_TABLES) | set(org_erasure.BOOKKEEPING_TABLES),
        "the personal-data registry (registry_tables.TABLES / NO_PERSONAL_DATA)": set(TABLES) | set(NO_PERSONAL_DATA),
        "the models (Base.metadata)": set(Base.metadata.tables),
    }


def missing_from_inventory(schema: Mapping[str, Iterable[str]], known: Mapping[str, set[str]] | None = None) -> dict[str, list[str]]:
    """table -> the inventories that do not know it, for every table of `schema` with an organisation column."""
    known = inventory() if known is None else known
    out: dict[str, list[str]] = {}
    for table, columns in sorted(schema.items()):
        if table in OUTSIDE_THE_ORM or not org_columns(columns):
            continue
        lacking = [name for name, tables in known.items() if table not in tables]
        if lacking:
            out[table] = lacking
    return out


def explain(missing: Mapping[str, list[str]]) -> str:
    return "; ".join(f"{t}: not in {', '.join(w)}" for t, w in missing.items())
