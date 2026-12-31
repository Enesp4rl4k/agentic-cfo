"""A background task a request started ends before the test's client (and its database) goes.

`app.core.background.spawn` outlives the request on purpose (the audit row, the auto-chain). In a test it also outlived
the test: the event loop was closed with the task still inside `AsyncSession.close()`, the loop's teardown cancelled it
there, and the pool logged `Exception during reset or similar` (CancelledError) and left the connection for the garbage
collector to report in whichever test ran next.
"""
from __future__ import annotations

import asyncio

from sqlalchemy import text

from app.core import background
from tests.api_helpers import bellek_istemcisi


async def test_a_spawned_task_is_finished_when_the_client_closes() -> None:
    finished: list[bool] = []
    async with bellek_istemcisi() as client:

        async def work() -> None:
            async with client._maker() as db:  # type: ignore[attr-defined]
                await db.execute(text("select 1"))
                await asyncio.sleep(0.05)
            finished.append(True)

        task = background.spawn(work(), name="test-outlives-the-request")
    assert finished == [True]
    assert task.done() and not task.cancelled()
    assert background.running() == 0
