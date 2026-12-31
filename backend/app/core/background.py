"""Work that outlives the request that started it.

`asyncio.create_task(...)` with the result thrown away had three problems here:

- The event loop keeps only a weak reference to a task. One nobody holds can be
  garbage-collected before it finishes — an audit row or a whole agent job
  silently never completes.
- An exception in it is reported, at best, as "Task exception was never
  retrieved" when the task is collected — no job, no org, often nothing.
- Handlers passed their own request `db` session into the task. The request
  keeps using that session, and closes it on return, while the task is still
  reading through it; an AsyncSession does not allow concurrent use.

`spawn` holds the task until it ends and logs its failure under its name.
`with_session` gives the work a session of its own.
`drain` is for shutdown: the record-writing tasks still in flight finish before the engine is disposed.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

_RUNNING: set[asyncio.Task[Any]] = set()

# Tasks that write a record of something that already happened (middleware/audit.py, platform/llm_egress/audit.py).
# Each is one short insert; losing one is a hole in the audit trail, so a shutdown waits for these (and only these:
# an agent job can run for minutes and is cancelled with the loop, as before).
RECORD_TASKS = ("audit-log", "llm-call-log")
DRAIN_TIMEOUT_SECONDS = 10.0  # under the API container's stop_grace_period (30 s); an audit write gives up after 3 s


def spawn(coro: Coroutine[Any, Any, T], *, name: str) -> asyncio.Task[T]:
    """Run `coro` in the background, held until it ends; a failure is logged."""
    task = asyncio.get_running_loop().create_task(coro, name=name)
    _RUNNING.add(task)
    task.add_done_callback(_finished)
    return task


def _finished(task: asyncio.Task[Any]) -> None:
    _RUNNING.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error("Background task %s failed", task.get_name(), exc_info=exc)


async def with_session(work: Callable[[Any], Awaitable[T]]) -> T:
    """Run `work(db)` on a session opened for it, not borrowed from a request."""
    from app.database import session_factory

    async with session_factory()() as db:
        return await work(db)


def running() -> int:
    """How many background tasks are still in flight (for tests and shutdown)."""
    return len(_RUNNING)


async def drain(names: tuple[str, ...] = RECORD_TASKS, timeout: float = DRAIN_TIMEOUT_SECONDS) -> int:
    """Wait (at most `timeout` seconds) for the tasks named in `names` that are still in flight; returns how many did
    not finish. Called on shutdown before the database engine is disposed: the loop cancels what is left when it
    closes, and a cancelled task logs nothing, so the rows it would have written were lost without a trace."""
    pending = [t for t in list(_RUNNING) if not t.done() and t.get_name() in names]
    if not pending:
        return 0
    _, left = await asyncio.wait(pending, timeout=timeout)
    if left:
        logger.error("Shutdown: %d record-writing task(s) did not finish within %.0f s and are lost: %s",
                     len(left), timeout, sorted({t.get_name() for t in left}))
    return len(left)
