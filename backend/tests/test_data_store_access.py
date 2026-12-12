"""Least-privilege access to the data stores (readiness 8.12): the preflight findings about the Postgres role and the
Redis password, and what `docker-compose.prod.yml` and the bootstrap script pin so the stack cannot drift back to one
superuser role and an open Redis. The real proof is the CI job `Production stack (compose)` (`scripts/stack-ci.sh`)."""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.core.preflight import FATAL, WARN, PreflightError, check_settings, enforce
from app.core.preflight_datastores import db_role_findings, role_problems
from tests.db_helpers import gecici_motor
from tests.test_preflight import CLEAN_ENV, codes, production_settings

REPO = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((REPO / "docker-compose.prod.yml").read_text(encoding="utf-8"))
SERVICES: dict[str, Any] = COMPOSE["services"]
RUNNING = ("backend", "worker", "worker-maintenance")

NO_PASSWORD = "redis://redis:6379/0"
WITH_PASSWORD = "redis://:" + "x" * 12 + "@redis:6379/0"  # built at runtime: no credential-shaped literal


def _env(name: str) -> dict[str, str]:
    env = SERVICES[name].get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) if "=" in item else (item, "") for item in env)
    return {k: str(v) for k, v in env.items()}


# ── Redis password ────────────────────────────────────────────────────────────

def test_a_redis_url_without_a_password_is_fatal_when_the_deployment_insists() -> None:
    s = production_settings(redis_url=NO_PASSWORD, redis_require_password=True)
    assert "redis_no_password" in codes(check_settings(s, CLEAN_ENV), FATAL)
    with pytest.raises(PreflightError, match="redis_no_password"):
        enforce(s, CLEAN_ENV)


def test_without_the_flag_a_passwordless_redis_is_only_a_warning() -> None:
    findings = check_settings(production_settings(redis_url=NO_PASSWORD), CLEAN_ENV)
    assert "redis_no_password" in codes(findings, WARN) and "redis_no_password" not in codes(findings, FATAL)


def test_a_redis_url_with_a_password_passes_and_localhost_is_left_alone() -> None:
    assert "redis_no_password" not in codes(check_settings(production_settings(redis_url=WITH_PASSWORD, redis_require_password=True), CLEAN_ENV))
    assert "redis_no_password" not in codes(check_settings(production_settings(), CLEAN_ENV))  # default localhost URL
    # ... unless the deployment insists: then even localhost needs a password.
    s = production_settings(redis_require_password=True)
    assert "redis_no_password" in codes(check_settings(s, CLEAN_ENV), FATAL)


def test_an_empty_password_in_the_url_counts_as_none() -> None:
    s = production_settings(redis_url="redis://:@redis:6379/0", redis_require_password=True)
    assert "redis_no_password" in codes(check_settings(s, CLEAN_ENV), FATAL)


# ── Database role ─────────────────────────────────────────────────────────────

def test_a_plain_dml_role_has_no_problems_and_every_excess_is_named() -> None:
    assert role_problems("aicfo_app", superuser=False, createdb=False, createrole=False, can_create=False) == []
    out = role_problems("aicfo", superuser=True, createdb=True, createrole=True, can_create=True)
    assert len(out) == 4 and all(line.startswith("database role `aicfo` ") for line in out)


class _Result:
    def __init__(self, row: dict[str, Any] | None) -> None:
        self._row = row

    def mappings(self) -> _Result:
        return self

    def first(self) -> dict[str, Any] | None:
        return self._row


class _Conn:
    def __init__(self, dialect: str, row: dict[str, Any] | None) -> None:
        self.dialect = type("D", (), {"name": dialect})()
        self._row = row

    async def execute(self, _statement: Any) -> _Result:
        return _Result(self._row)


def _role(**flags: bool) -> dict[str, Any]:
    return {"name": "aicfo", "superuser": False, "createdb": False, "createrole": False, "can_create": False, **flags}


def test_the_owner_role_is_fatal_for_a_service_that_insists_and_a_warning_otherwise() -> None:
    owner = _Conn("postgresql", _role(superuser=True, can_create=True))
    strict = asyncio.run(db_role_findings(owner, production_settings(db_require_least_privilege=True)))
    lenient = asyncio.run(db_role_findings(owner, production_settings()))
    assert [(f.code, f.severity) for f in strict] == [("db_role_too_privileged", FATAL)]
    assert [(f.code, f.severity) for f in lenient] == [("db_role_too_privileged", WARN)]
    assert "superuser" in strict[0].message and "CREATE" in strict[0].message


def test_the_application_role_and_sqlite_pass() -> None:
    s = production_settings(db_require_least_privilege=True)
    assert asyncio.run(db_role_findings(_Conn("postgresql", _role()), s)) == []
    assert asyncio.run(db_role_findings(_Conn("sqlite", None), s)) == []
    assert asyncio.run(db_role_findings(_Conn("postgresql", None), s)) == []


def test_any_single_excess_privilege_is_enough() -> None:
    s = production_settings(db_require_least_privilege=True)
    for flag in ("superuser", "createdb", "createrole", "can_create"):
        assert asyncio.run(db_role_findings(_Conn("postgresql", _role(**{flag: True})), s)), flag


def test_the_role_query_runs_on_a_real_connection_when_there_is_one() -> None:
    """SQLite has no pg_roles: `db_role_findings` returns before it asks. (The query itself runs in CI's stack job.)"""
    async def run() -> list[Any]:
        engine = gecici_motor()
        try:
            async with engine.connect() as conn:
                return await db_role_findings(conn, production_settings(db_require_least_privilege=True))
        finally:
            await engine.dispose()  # in the loop that opened it: no "Event loop is closed" at teardown

    assert asyncio.run(run()) == []


# ── docker-compose.prod.yml ───────────────────────────────────────────────────

def test_only_migrate_connects_as_the_owner() -> None:
    migrate = _env("migrate")
    assert migrate["POSTGRES_USER"].startswith("${POSTGRES_USER") and migrate["POSTGRES_PASSWORD"].startswith("${POSTGRES_PASSWORD")
    for name in RUNNING:
        env = _env(name)
        assert env["POSTGRES_USER"].startswith("${POSTGRES_APP_USER"), name
        assert env["POSTGRES_PASSWORD"].startswith("${POSTGRES_APP_PASSWORD"), name
        assert env["POSTGRES_PASSWORD"] != migrate["POSTGRES_PASSWORD"], name


def test_the_services_insist_on_the_least_privilege_role_and_the_migrate_job_does_not() -> None:
    for name in RUNNING:
        env = _env(name)
        assert env["DB_REQUIRE_LEAST_PRIVILEGE"] == "true" and env["REDIS_REQUIRE_PASSWORD"] == "true", name
    assert _env("migrate")["DB_REQUIRE_LEAST_PRIVILEGE"] == "false"  # it IS the owner


def test_migrate_creates_the_checkpoint_tables_before_the_preflight() -> None:
    command = " ".join(SERVICES["migrate"]["command"])
    assert command.index("alembic upgrade head") < command.index("app.agents.checkpoint_setup") < command.index("app.core.preflight --db")


def test_every_backend_service_reaches_redis_with_the_password() -> None:
    for name in ("migrate", *RUNNING):
        env = _env(name)
        assert env["REDIS_URL"] == "redis://redis:6379/0" and env["REDIS_PASSWORD"].startswith("${REDIS_PASSWORD:?"), name


def test_redis_requires_the_password_and_its_health_check_authenticates() -> None:
    redis = SERVICES["redis"]
    assert "--requirepass" in " ".join(redis["command"])
    assert "$$REDIS_PASSWORD" in " ".join(redis["command"]) and "${REDIS_PASSWORD" not in " ".join(redis["command"])  # not on the command line
    env = _env("redis")
    assert env["REDIS_PASSWORD"].startswith("${REDIS_PASSWORD:?") and env["REDISCLI_AUTH"].startswith("${REDIS_PASSWORD")
    assert "PONG" in " ".join(redis["healthcheck"]["test"])  # an unauthenticated `ping` answers NOAUTH: not healthy
    assert "ports" not in redis


def test_postgres_gets_the_init_script_and_the_application_credentials() -> None:
    postgres = SERVICES["postgres"]
    assert "./deploy/postgres/10-app-role.sh:/docker-entrypoint-initdb.d/10-app-role.sh:ro" in postgres["volumes"]
    env = " ".join(postgres["environment"])
    assert "POSTGRES_APP_USER=" in env and "POSTGRES_APP_PASSWORD=${POSTGRES_APP_PASSWORD:?" in env


def test_no_service_other_than_migrate_and_postgres_sees_the_owner_password_value() -> None:
    for name in RUNNING:
        assert "${POSTGRES_PASSWORD" not in " ".join(_env(name).values()), name


# ── the bootstrap script ──────────────────────────────────────────────────────

SCRIPT = (REPO / "deploy" / "postgres" / "10-app-role.sh").read_text(encoding="utf-8")


def test_the_bootstrap_script_grants_dml_only_and_never_ddl() -> None:
    assert "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS" in SCRIPT
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public" in SCRIPT
    assert "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public" in SCRIPT
    assert SCRIPT.count("ALTER DEFAULT PRIVILEGES FOR ROLE") == 2  # tables and sequences the owner creates later
    assert "REVOKE CREATE ON SCHEMA public FROM PUBLIC" in SCRIPT
    granted = " ".join(re.findall(r"GRANT ([^']*?) ON", SCRIPT))
    for forbidden in ("ALL PRIVILEGES", "TRUNCATE", "REFERENCES", "TRIGGER", "CREATE,", "SUPERUSER,"):
        assert forbidden not in granted, forbidden
    assert "TO %I" in SCRIPT and "\\getenv app_password POSTGRES_APP_PASSWORD" in SCRIPT  # the password is not on a command line


def test_the_bootstrap_script_is_idempotent_and_refuses_the_owner_as_the_application_role() -> None:
    assert "WHERE NOT EXISTS (SELECT 1 FROM pg_roles" in SCRIPT and "ALTER ROLE" in SCRIPT
    assert '"$POSTGRES_APP_USER" != "$POSTGRES_USER"' in SCRIPT
    assert "ON_ERROR_STOP=1" in SCRIPT


def test_the_script_is_executable_in_git() -> None:
    import subprocess

    out = subprocess.run(["git", "ls-files", "-s", "deploy/postgres/10-app-role.sh"], cwd=REPO, capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout:
        pytest.skip("not a git checkout")
    assert out.stdout.startswith("100755"), out.stdout


# ── no runtime DDL for the application role ───────────────────────────────────

class _Pool:
    def __init__(self, row: Any = None, error: Exception | None = None) -> None:
        self._row, self._error = row, error

    def connection(self) -> Any:
        pool = self

        class _Ctx:
            def __enter__(self) -> Any:
                return self

            def __exit__(self, *_: Any) -> None:
                return None

            def execute(self, _sql: str) -> Any:
                if pool._error:
                    raise pool._error
                return type("R", (), {"fetchone": lambda _self: pool._row})()

        return _Ctx()


class _Saver:
    MIGRATIONS = ["m0", "m1", "m2"]


def test_the_checkpoint_setup_is_skipped_when_the_library_tables_are_current() -> None:
    from psycopg import errors

    from app.agents.checkpointer import _schema_current

    assert _schema_current(_Pool({"v": 2}), _Saver()) is True
    assert _schema_current(_Pool({"v": 1}), _Saver()) is False  # behind: setup() has to run (owner or development)
    assert _schema_current(_Pool(None), _Saver()) is False
    assert _schema_current(_Pool(error=errors.UndefinedTable("no table")), _Saver()) is False
    assert _schema_current(_Pool({"v": 2}), object()) is False  # a library layout we do not know: let setup() decide


def test_agent_memory_only_runs_ddl_when_its_table_is_missing() -> None:
    from app.services.agent_memory import _PostgreSQLBackend

    class Conn:
        def __init__(self, exists: bool) -> None:
            self.exists, self.statements = exists, []

        async def fetchval(self, _sql: str) -> bool:
            return self.exists

        async def execute(self, sql: str) -> None:
            self.statements.append(sql)

    class Acquire:
        def __init__(self, conn: Conn) -> None:
            self.conn = conn

        async def __aenter__(self) -> Conn:
            return self.conn

        async def __aexit__(self, *_: Any) -> None:
            return None

    class FakePool:
        def __init__(self, conn: Conn) -> None:
            self.conn = conn

        def acquire(self) -> Acquire:
            return Acquire(self.conn)

    def run(exists: bool) -> list[str]:
        import sys
        import types

        conn = Conn(exists)

        async def create_pool(*_a: Any, **_k: Any) -> FakePool:
            return FakePool(conn)

        fake = types.SimpleNamespace(create_pool=create_pool)
        saved = sys.modules.get("asyncpg")
        sys.modules["asyncpg"] = fake  # type: ignore[assignment]
        try:
            asyncio.run(_PostgreSQLBackend("postgresql://x")._get_pool())
        finally:
            if saved is None:
                del sys.modules["asyncpg"]
            else:
                sys.modules["asyncpg"] = saved
        return conn.statements

    assert run(exists=True) == []  # the application role never needs CREATE for it
    assert len(run(exists=False)) == 3  # a development database nobody migrated


def test_migration_082_creates_the_table_the_memory_store_expects() -> None:
    text = (REPO / "backend" / "alembic" / "versions" / "082_agent_memory_episodes.py").read_text(encoding="utf-8")
    ddl = _PG_DDL_COLUMNS.findall(text)
    from app.services.agent_memory import _PostgreSQLBackend

    assert ddl == _PG_DDL_COLUMNS.findall(_PostgreSQLBackend._CREATE)
    assert "idx_ame_org" in text and "idx_ame_agent" in text


_PG_DDL_COLUMNS = re.compile(r"^\s+(\w+)\s+(TEXT|REAL)\b[^\n,]*", re.M)


def test_the_redis_password_setting_goes_into_the_url_every_client_reads() -> None:
    from app.config import Settings

    password = "a1" * 8
    s = Settings(_env_file=None, redis_url="redis://redis:6379/0", redis_password=password)
    assert s.redis_url == f"redis://:{password}@redis:6379/0"
    keep = Settings(_env_file=None, redis_url="redis://:own@redis:6379/0", redis_password=password)
    assert keep.redis_url == "redis://:own@redis:6379/0"  # a password already in the URL wins
    assert Settings(_env_file=None, redis_url="redis://redis:6379/0").redis_url == "redis://redis:6379/0"
    # ... and the preflight sees the final URL: with the setting there is nothing to refuse.
    assert "redis_no_password" not in codes(check_settings(production_settings(redis_url="redis://redis:6379/0", redis_password=password, redis_require_password=True), CLEAN_ENV))
