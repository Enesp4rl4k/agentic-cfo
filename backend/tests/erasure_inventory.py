"""One question, asked of any schema: is every table that points at an organisation in the erasure inventory?

The inventory is what the erasure plan, the final sweep, the write guard, the retention registry and the KVKK document
all derive from (`Base.metadata` through `org_erasure.derive_scope`). A table that exists only as a migration is not in
it, so its rows outlive their organisation: that is how `usage_events` and `temporal_analysis_events` slipped through
(review of #166). This module compares the tables of a SCHEMA (the migrations' own, or a migrated database's) with the
inventory, so the next such table fails by name instead of being found by a reviewer.

Two rules close the class (follow-up of the review of #167: the first rule alone misses a table linked to an
organisation only indirectly, through `job_id`, `company_id`, ...):

* EVERY table of the migrated schema has an ORM model, or is listed in `OUTSIDE_THE_ORM` with a reason (a table
  with a model is in the erasure plan, the write guard and the registry; one without is invisible to all of them);
* EVERY model table is classified by the erasure plan exactly once (`classify`): covered (derived as organisation
  data), special (handled by dedicated code), ledger (the erasure's own proof records) or explicitly not
  organisation data (`NOT_ORG_DATA`, with a reason, and it must really have no organisation column).
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

# A column that names an organisation: org_id, client_org_id, organisation_id, organization_id, tenant_id.
ORG_COLUMN = re.compile(r"(?:^|_)org(?:ani[sz]ation)?_id$|^tenant_id$")

# Tables that exist (or may exist) in a database WITHOUT an ORM model, each with the reason it is allowed and the code that
# handles it. Org-referencing ones are erased by named code (and a registry store); the rest hold no organisation data.
OUTSIDE_THE_ORM: dict[str, str] = {
    "agent_memory_episodes": "created by the agent-memory backend; erased by privacy.ephemeral (registry store `agent_memory`)",
    "agent_memory": "the same store on SQLite (development); erased by privacy.ephemeral",
    "alembic_version": "Alembic's own bookkeeping: one revision id, no organisation, no person",
    "checkpoints": "the langgraph library's PostgresSaver table (agent state keyed by thread id `<org_id>:<job>:<run>`); erased by "
                   "privacy.ephemeral and purged by retention (registry store `agent_checkpoints`)",
    "checkpoint_blobs": "the langgraph library's PostgresSaver table; erased and purged with `checkpoints`",
    "checkpoint_writes": "the langgraph library's PostgresSaver table; erased and purged with `checkpoints`",
    "checkpoint_migrations": "the langgraph library's own version table: migration numbers, no data",
}

# Model tables that hold no organisation's data at all, with the reason. Each must also be declared in the erasure plan
# (`org_erasure.SPECIAL_TABLES`) and must have no organisation column: `classify` checks both.
NOT_ORG_DATA: dict[str, str] = {
    "login_attempts": "failed sign-in record: a hash of the typed address and an IP, no organisation; deleted after a day",
    "ops_state": "platform-wide operator facts (last backup report): one row per fact, no organisation, no person",
}


def org_columns(columns: Iterable[str]) -> list[str]:
    return [c for c in columns if ORG_COLUMN.search(c)]


def without_a_model(schema: Iterable[str], models: Iterable[str] | None = None) -> list[str]:
    """Tables of a schema that have neither an ORM model nor an `OUTSIDE_THE_ORM` entry: invisible to the erasure plan,
    the write guard and the registry, whatever their columns (so a table linked only through `job_id` is caught too)."""
    if models is None:
        import app.models  # noqa: F401  (every table registered)
        from app.database import Base

        models = Base.metadata.tables
    known = set(models) | set(OUTSIDE_THE_ORM)
    return sorted(t for t in schema if t not in known)


def stale_outside_the_orm(models: Iterable[str] | None = None) -> list[str]:
    """`OUTSIDE_THE_ORM` entries that now have a model (the entry must go: the model's classification is the truth)
    or have no reason."""
    if models is None:
        import app.models  # noqa: F401
        from app.database import Base

        models = Base.metadata.tables
    have = set(models)
    return sorted(t for t, why in OUTSIDE_THE_ORM.items() if t in have or not why.strip())


def classify(metadata: object | None = None) -> dict[str, str]:
    """model table -> `covered` | `special` | `ledger` | `not_org_data`. Raises AssertionError naming a table that fits none
    (the erasure would never see it), fits several (two plans disagree), or claims `not_org_data` falsely."""
    import app.models  # noqa: F401
    from app.database import Base
    from app.services import org_erasure

    md = Base.metadata if metadata is None else metadata
    tables = dict(md.tables)  # type: ignore[attr-defined]
    covered = set(org_erasure.derive_scope(md))  # type: ignore[arg-type]
    special, ledger = set(org_erasure.SPECIAL_TABLES), set(org_erasure.BOOKKEEPING_TABLES)
    not_org = set(NOT_ORG_DATA)
    out: dict[str, str] = {}
    problems: list[str] = []
    for name, table in sorted(tables.items()):
        homes = [label for label, group in (("covered", covered), ("special", special - not_org),
                                            ("ledger", ledger), ("not_org_data", not_org)) if name in group]
        if len(homes) != 1:
            problems.append(f"{name}: {'classified as ' + ' and '.join(homes) if homes else 'not classified'}")
            continue
        out[name] = homes[0]
        if homes[0] == "special" and not org_erasure.SPECIAL_TABLES[name].strip():
            problems.append(f"{name}: special without a reason")
        if homes[0] == "not_org_data":
            if name not in special:
                problems.append(f"{name}: declared not organisation data but not declared in org_erasure.SPECIAL_TABLES")
            if org_columns(c.name for c in table.columns):
                problems.append(f"{name}: declared not organisation data but has an organisation column")
    for name in sorted(not_org - set(tables)):
        problems.append(f"{name}: in NOT_ORG_DATA but not a model")
    assert not problems, "; ".join(problems)
    return out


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
