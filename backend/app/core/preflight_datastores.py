"""Preflight findings about HOW the application reaches its data stores (split out of `preflight.py`, which is at the
module-length ceiling): the Postgres role it connects as and the Redis password.

* The application role must be a plain DML role: no superuser, no CREATEDB / CREATEROLE, and no CREATE on the `public`
  schema. Schema changes belong to the owner role that runs `alembic upgrade head` (the compose `migrate` job); a
  compromised API process should not be able to drop or alter a table. docs/ops/runbook.md, §7.
* Redis must not be reachable without a password (the queue, the rate limiter, the LLM budget and the locks live there).

`DB_REQUIRE_LEAST_PRIVILEGE` / `REDIS_REQUIRE_PASSWORD` decide whether a violation is FATAL (docker-compose.prod.yml sets
both) or only a WARN (the Helm/k8s manifests, which do not have these roles yet). Findings are pure: nothing is logged
or raised here."""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from app.config import Settings
    from app.core.preflight import Finding

_ROLE_QUERY = (
    "SELECT r.rolname AS name, r.rolsuper AS superuser, r.rolcreatedb AS createdb, r.rolcreaterole AS createrole, "
    "has_schema_privilege(r.rolname, 'public', 'CREATE') AS can_create "
    "FROM pg_roles r WHERE r.rolname = current_user"
)


def _finding(code: str, message: str, *, strict: bool) -> Finding:
    from app.core.preflight import _fatal, _warn

    return _fatal(code, message) if strict else _warn(code, message)


def redis_findings(settings: Settings, env: Mapping[str, str]) -> list[Finding]:
    """No password in REDIS_URL, in production. FATAL when REDIS_REQUIRE_PASSWORD is on, a WARN otherwise (not for localhost)."""
    from app.core.preflight import is_production

    if not settings.redis_url or not is_production(settings, env):
        return []
    try:
        password = urlsplit(settings.redis_url).password
    except ValueError:
        password = None
    if password:
        return []
    from app.core.preflight import _is_localhost

    if _is_localhost(settings.redis_url) and not settings.redis_require_password:
        return []  # a developer's own Redis on the same machine: nothing to say unless the deployment insists
    return [_finding("redis_no_password", (
        "REDIS_URL carries no password: anything that reaches the Redis port can read the queue and the budget counters "
        "and enqueue jobs. Set REDIS_PASSWORD (docker-compose.prod.yml builds the URL from it) or put the password in "
        "REDIS_URL (redis://:<password>@host:6379/0)."), strict=settings.redis_require_password)]


def role_problems(name: str, *, superuser: bool, createdb: bool, createrole: bool, can_create: bool) -> list[str]:
    """What is too much for an application role, in words."""
    problems = []
    if superuser:
        problems.append("is a superuser")
    if createdb:
        problems.append("can create databases")
    if createrole:
        problems.append("can create roles")
    if can_create:
        problems.append("can CREATE objects in the `public` schema (the owner's right: it could alter or drop any table)")
    return [f"database role `{name}` " + problem for problem in problems]


async def db_role_findings(conn: Any, settings: Settings) -> list[Finding]:
    """Inspect the role this connection runs as. SQLite (development) has no roles: nothing to say."""
    from sqlalchemy import text

    if conn.dialect.name != "postgresql":
        return []
    row = (await conn.execute(text(_ROLE_QUERY))).mappings().first()
    if row is None:
        return []
    problems = role_problems(
        str(row["name"]), superuser=bool(row["superuser"]), createdb=bool(row["createdb"]),
        createrole=bool(row["createrole"]), can_create=bool(row["can_create"]),
    )
    if not problems:
        return []
    return [_finding("db_role_too_privileged", (
        "; ".join(problems) + ". The application must connect as the DML-only role (POSTGRES_APP_USER / "
        "POSTGRES_APP_PASSWORD in docker-compose.prod.yml); only the `migrate` job uses the owner. Upgrade of an existing "
        "volume: docs/ops/runbook.md §7."), strict=settings.db_require_least_privilege)]
