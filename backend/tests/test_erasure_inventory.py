"""Every table the MIGRATIONS create has a model (or an explicit reason), and every model is classified by the erasure plan.

Rule 1 (the original): a migrated table with an organisation reference is in the erasure inventory (fails by name).
Rule 2 and 3 (follow-up of the review of #167): the first rule missed a migration-only table linked to an organisation
only indirectly (`job_id`, `company_id`, ...), so now EVERY migrated table needs an ORM model or an `OUTSIDE_THE_ORM`
entry with a reason, and every model is classified exactly once by the erasure plan (`erasure_inventory.classify`).

The migrated schema is what production has; the models are what the erasure derives its plan from. The two drifted
(review of #166): `usage_events`, `temporal_analysis_events` and `billing_subscriptions` were migrations only, so the
erasure, the final sweep and the write guard never saw them. This test reads the migrations (no database needed) and
the Postgres twin in `test_erasure_tombstone_postgres.py` reads the migrated database itself.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from tests.erasure_inventory import (
    NOT_ORG_DATA,
    OUTSIDE_THE_ORM,
    classify,
    explain,
    inventory,
    missing_from_inventory,
    org_columns,
    stale_outside_the_orm,
    without_a_model,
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


RAW_CREATE = re.compile(r"\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[\"`]?([A-Za-z_][A-Za-z0-9_]*)", re.I)


def migrated_schema(versions: Path = VERSIONS) -> dict[str, list[str]]:
    """table -> columns after every migration's `upgrade()`, in order: create_table / drop_table / rename_table /
    add_column / drop_column (the operations the chain uses to change a table's shape), and a table made by a raw
    `CREATE TABLE` string (columns unknown: an empty list, but the table is there)."""
    schema: dict[str, list[str]] = {}
    files = sorted(versions.glob("[0-9]*.py"), key=lambda p: p.name)
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "upgrade"):
            for const in (n for n in ast.walk(fn) if isinstance(n, ast.Constant) and isinstance(n.value, str)):
                for raw in RAW_CREATE.findall(const.value):
                    schema.setdefault(raw, [])
            for call in (n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
                op, args = call.func.attr, call.args
                table = args[0].value if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str) else None
                if table is None:
                    continue
                if op == "create_table":
                    schema[table] = _column_names(call)
                elif op == "drop_table":
                    schema.pop(table, None)
                elif op == "rename_table" and len(args) > 1 and isinstance(args[1], ast.Constant):
                    schema[str(args[1].value)] = schema.pop(table, [])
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
    assert {"agent_memory_episodes", "agent_memory"} <= set(OUTSIDE_THE_ORM)


# ── Rule 2: every migrated table has a model or an explicit reason ────────────────────────────────────────────────────

def test_every_migrated_table_has_a_model_or_an_explicit_reason() -> None:
    missing = without_a_model(migrated_schema())
    assert not missing, (
        f"tables the migrations create that have no ORM model and are not in tests/erasure_inventory.OUTSIDE_THE_ORM: {missing}. "
        "A table without a model is invisible to the erasure plan, the write guard and the registry, whatever its columns "
        "(a link through job_id or company_id is not an organisation column). Add a model with the migration's exact columns, "
        "or list the table in OUTSIDE_THE_ORM with the reason and the code that handles it."
    )


def test_the_outside_the_orm_list_is_not_stale() -> None:
    assert stale_outside_the_orm() == [], "an OUTSIDE_THE_ORM entry now has a model (remove it) or lacks a reason"
    assert set(OUTSIDE_THE_ORM) >= {"agent_memory_episodes", "agent_memory", "alembic_version", "checkpoints"}


def _migration(tmp_path: Path, name: str, body: str) -> Path:
    versions = tmp_path / "versions"
    versions.mkdir(exist_ok=True)
    (versions / name).write_text(f"import sqlalchemy as sa\nfrom alembic import op\n\n\ndef upgrade():\n{body}\n", encoding="utf-8")
    return versions


@pytest.mark.parametrize("body, table", [
    ('    op.create_table("job_notes", sa.Column("id", sa.String(36)), sa.Column("job_id", sa.String(36)))', "job_notes"),
    ('    op.create_table("company_files", sa.Column("id", sa.String(36)), sa.Column("company_id", sa.String(36)))', "company_files"),
    ('    op.create_table("stray", sa.Column("id", sa.String(36)))', "stray"),
    ('    op.execute("CREATE TABLE IF NOT EXISTS raw_made (id VARCHAR(36) PRIMARY KEY, job_id VARCHAR(36))")', "raw_made"),
    ('    op.create_table("old_name", sa.Column("id", sa.String(36)))\n    op.rename_table("old_name", "renamed_stray")', "renamed_stray"),
])
def test_a_migration_only_table_is_caught_whatever_its_columns(tmp_path: Path, body: str, table: str) -> None:
    """Mutation: a migration (a temp file) adds a table no model has. Rule 1 (organisation column) misses all but the
    first kind of table; rule 2 names every one of them."""
    versions = _migration(tmp_path, "999_mutation.py", body)
    schema = migrated_schema(versions)
    assert table in schema
    assert without_a_model(schema) == [table]
    if table == "job_notes":  # linked only through job_id: rule 1 does not see it, rule 2 does
        assert org_columns(schema[table]) == [] and missing_from_inventory(schema) == {}


def test_a_table_dropped_again_is_not_reported_and_a_modelled_one_is_not_either(tmp_path: Path) -> None:
    versions = _migration(tmp_path, "998_up_and_down.py",
                          '    op.create_table("temp_thing", sa.Column("id", sa.String(36)))\n    op.drop_table("temp_thing")\n'
                          '    op.create_table("transactions", sa.Column("id", sa.String(36)))')
    assert without_a_model(migrated_schema(versions)) == []


# ── Rule 3: every model is classified by the erasure plan, exactly once ───────────────────────────────────────────────

def test_every_model_is_classified_by_the_erasure_plan_exactly_once() -> None:
    kinds = classify()
    from app.database import Base

    assert set(kinds) == set(Base.metadata.tables)
    assert set(kinds.values()) == {"covered", "special", "ledger", "not_org_data"}, kinds.values()
    assert {t for t, k in kinds.items() if k == "not_org_data"} == set(NOT_ORG_DATA)
    assert kinds["transactions"] == "covered" and kinds["users"] == "special" and kinds["org_erasure_records"] == "ledger"


def _copy_metadata():
    from sqlalchemy import MetaData

    from app.database import Base

    md = MetaData()
    for table in Base.metadata.tables.values():
        table.to_metadata(md)
    return md


def test_a_model_the_erasure_plan_does_not_know_fails_by_name() -> None:
    """Mutation: models (temp metadata) linked to an organisation only indirectly, or not at all."""
    from sqlalchemy import Column, String, Table, Text

    md = _copy_metadata()
    Table("job_notes", md, Column("id", String(36), primary_key=True), Column("job_id", String(36)), Column("note", Text))
    Table("company_files", md, Column("id", String(36), primary_key=True), Column("company_id", String(36)))
    with pytest.raises(AssertionError) as caught:
        classify(md)
    assert "job_notes: not classified" in str(caught.value) and "company_files: not classified" in str(caught.value)
    assert "transactions" not in str(caught.value)


def test_not_org_data_cannot_be_claimed_by_a_table_with_an_organisation_column(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mutation: `transactions` (it has `org_id`) declared not organisation data."""
    monkeypatch.setitem(NOT_ORG_DATA, "transactions", "wrongly claimed")
    with pytest.raises(AssertionError) as caught:
        classify()
    assert "transactions" in str(caught.value)
