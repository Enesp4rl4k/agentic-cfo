"""Create or upgrade the LangGraph checkpoint tables as the OWNER role: `python -m app.agents.checkpoint_setup`.

The compose `migrate` job runs it right after `alembic upgrade head`, with the owner's database credentials. The
library creates its own tables (`CREATE TABLE`, `CREATE INDEX CONCURRENTLY`), which the application role cannot do: at
runtime `checkpointer._postgres_saver` only reads the library's migration table and skips `setup()` when it is current.
Nothing happens (exit 0) when the checkpointer backend is not Postgres."""
from __future__ import annotations

import sys


def main() -> int:
    from app.agents import checkpointer
    from app.config import get_settings

    backend = checkpointer.resolve_checkpoint_backend()
    if backend != "postgres":
        print(f"checkpoint_setup: backend is {backend}, nothing to create")
        return 0
    checkpointer._postgres_saver(get_settings().database_url_sync)  # setup() runs here; the pool's threads are daemons
    print("checkpoint_setup: checkpoint tables are current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
