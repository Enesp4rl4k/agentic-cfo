"""The erasure heartbeat, driven by the test instead of by time.

Put in place of `asyncio` inside `erasure_flow`, its pause ends only when the test says so: no assertion depends on how
fast the machine is (a runner that stalled longer than a shortened stale limit used to release a live claim)."""
from __future__ import annotations

import asyncio

from app.services.privacy import erasure_flow


class SteppedHeartbeat:
    create_task = staticmethod(asyncio.create_task)

    def __init__(self) -> None:
        self._asleep, self._wake = asyncio.Event(), asyncio.Event()

    async def sleep(self, seconds: float) -> None:
        assert seconds == erasure_flow.HEARTBEAT.total_seconds()
        self._asleep.set()
        await self._wake.wait()
        self._wake.clear()

    async def _until_asleep(self) -> None:
        await asyncio.wait_for(self._asleep.wait(), timeout=60)  # a deadlock guard, not a pace

    async def beat(self) -> None:
        """Let the heartbeat run once; returns when its write is over and it is pausing again."""
        await self._until_asleep()
        self._asleep.clear()
        self._wake.set()
        await self._until_asleep()
