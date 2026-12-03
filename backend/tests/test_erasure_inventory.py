"""Every table with an organisation reference, as the MIGRATIONS create it, is in the erasure inventory (fails by name).

The migrated schema is what production has; the models are what the erasure derives its plan from. The two drifted
(review of #166): `usage_events`, `temporal_analysis_events` and `billing_subscriptions` were migrations only, so the
erasure, the final sweep and the write guard never saw them. This test reads the migrations (no database needed) and
the Postgres twin in `test_erasure_tombstone_postgres.py` reads the migrated database itself.
"""
from __future__ import annotations

import ast
from pathlib import Path

from tests.erasure_inventory import (
    OUTSIDE_THE_ORM,
    explain,
    inventory,
    missing_from_inventory,
    org_columns,
)

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def _column_names(call: ast.Call) -> list[str]:
    names = []
    for arg in call.args:
        if isinstance(arg, ast.Call) and getattr(arg.func, "attr", "") == "Column" and arg.args:
            first = arg.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.append(first.value)
    return names


def migrated_schema() -> dict[str, list[str]]:
    """table -> columns after every migration's `upgrade()`, in order: create_table / drop_table / add_column /
    drop_column (the operations the chain uses to change a table's shape)."""
    schema: dict[str, list[str]] = {}
    files = sorted(VERSIONS.glob("[0-9]*.py"), key=lambda p: p.name)
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "upgrade"):
            for call in (n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
                op, args = call.func.attr, call.args
                table = args[0].value if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str) else None
                if table is None:
                    continue
                if op == "create_table":
                    schema[table] = _column_names(call)
                elif op == "drop_table":
                    schema.pop(table, None)
                elif op == "add_column":
                    schema.setdefault(table, []).extend(_column_names(call))
                elif op == "drop_column" and len(args) > 1 and isinstance(args[1], ast.Constant):
                    schema[table] = [c for c in schema.get(table, []) if c != args[1].value]
    return schema


def test_the_reader_of_the_migrations_sees_the_tables() -> None:
    schema = migrated_schema()
    assert len(schema) > 60, sorted(schema)
    # tables that were migration-only before the models existed: the reader must find them, or this test proves nothing
    for table in ("usage_events", "temporal_analysis_events", "billing_subscriptions", "organizations", "transactions"):
        assert table in schema, table
    assert "org_id" in schema["usage_events"] and "org_id" in schema["temporal_analysis_events"]


def test_every_migrated_table_with_an_organisation_reference_is_in_the_erasure_inventory() -> None:
    missing = missing_from_inventory(migrated_schema())
    assert not missing, (
        "tables the migrations create with an organisation column that the erasure inventory does not know, so their rows "
        f"would outlive the organisation: {explain(missing)}. Add a model (columns exactly as the migration made them) or "
        "classify the table in org_erasure.SPECIAL_TABLES, and register it in privacy/registry_tables.py."
    )


def test_the_check_names_a_table_the_inventory_lacks_and_ignores_the_ones_it_has() -> None:
    schema = {"brand_new_events": ["id", "org_id", "payload"], "smmm_musteri_kayit": ["id", "client_org_id"],
              "no_org_here": ["id", "name"], "transactions": ["id", "org_id"],
              "tenant_notes": ["id", "tenant_id"], "organisation_notes": ["id", "organisation_id"]}
    missing = missing_from_inventory(schema)
    assert sorted(missing) == ["brand_new_events", "organisation_notes", "tenant_notes"], missing
    assert all(len(w) == 4 for w in missing.values()), "a table in no inventory is missing from all four"
    assert org_columns(["id", "client_org_id", "organization_id", "norg_id", "org_idx"]) == ["client_org_id", "organization_id"]


def test_the_tables_that_were_invisible_are_in_every_inventory_now() -> None:
    known = inventory()
    for table in ("usage_events", "temporal_analysis_events", "billing_subscriptions"):
        lacking = [name for name, tables in known.items() if table not in tables]
        assert not lacking, f"{table} is not in {lacking}"
    assert set(OUTSIDE_THE_ORM) == {"agent_memory_episodes", "agent_memory"}
