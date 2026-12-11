"""The API refuses to start on a database whose schema is behind the code (readiness item 2.3).

`schema_state` (core/preflight.py) already compares the database's Alembic revision with the code's head and
`/ready` reports it. This module turns "behind" into a startup failure in a production-like environment, so
a forgotten `alembic upgrade head` cannot leave an API that answers some routes and 500s on the rest.

* Production-like (`is_production`: Postgres, or APP_ENV production/staging): `behind` stops the process (exit 1).
* Elsewhere: a warning only.
* `ahead` (a rollback of the code onto a newer schema) and `unknown` (a branched chain) are warnings everywhere:
  they are the operator's call, and `python -m app.core.preflight --db` still fails them for the deploy script.
* A database that cannot be reached at all is not a stale schema: the API starts and `/ready` says so.

Only the API process calls this. The migration command (`alembic upgrade head`) never imports `app.main`, so it
is not blocked.
"""
from __future__ import annotations

import logging
from typing import Any

from app.core import degraded

logger = logging.getLogger(__name__)


def _message(state: Any) -> str:
    return (
        f"database schema is {state.status}: database={state.current} code={','.join(state.heads) or '-'}. "
        "Run `alembic upgrade head` (the compose `migrate` job) before starting the API."
    )


async def enforce_schema_at_startup(settings: Any) -> None:
    from app.core.preflight import is_production, schema_state
    from app.database import engine

    try:
        async with engine().connect() as conn:
            state = await schema_state(conn)
    except Exception as exc:
        degraded.soft_fail("schema_guard.check", exc, propagate_programming=False)
        logger.warning("Schema check skipped: the database could not be read (/ready will report it)")
        return
    if state.status == "behind":
        if is_production(settings):
            logger.critical("STARTUP ABORTED — %s", _message(state))
            raise SystemExit(1)
        logger.warning("Schema check (not production, continuing): %s", _message(state))
    elif state.status in ("ahead", "unknown"):
        logger.warning("Schema check: %s", _message(state))
