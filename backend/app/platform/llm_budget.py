"""LLM token budget: a per-organisation daily + monthly cap and a global daily ceiling, enforced at the Model Gateway.

What is counted: tokens (prompt + completion). A call RESERVES an estimate BEFORE it leaves the process (an atomic
check-and-add, so N parallel calls cannot all pass at the limit) and SETTLES to the provider's reported usage after.
A response without usage is counted by a conservative estimate (chars / 3) and marked estimated by the caller.

Three counters per call, all in the BUSINESS calendar (Europe/Istanbul, `app.core.clock`): the organisation's day,
the organisation's month, and the global day. A guest (demo workspace, or no organisation known) is counted on a
fourth: the GUEST POOL's day, a combined ceiling well under the global one, so throwaway workspaces can never use up
the capacity real organisations need. One over its limit denies the call and nothing is added.

Store: the Redis the rate limiter uses (one Lua script = atomic across worker processes). Redis switched off by
configuration (DISABLE_REDIS / USE_SQLITE: dev and tests) uses a process-local store, single-process by nature.
Redis expected but unreachable FAILS CLOSED: the call is denied ("store_unavailable"), never allowed unlimited.

A denial raises `BudgetDenied`; the gateway turns it into `LLMBudgetExceeded` (an `LLMUnavailable`), so every caller
takes its existing deterministic fallback.
"""
from __future__ import annotations

import logging
import math
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from app.core import clock
from app.core.redis_client import get_redis, mark_unavailable, redis_enabled

logger = logging.getLogger(__name__)

OUTPUT_RESERVE_CAP = 4096  # a reservation holds at most this many completion tokens; settling adds any excess
UNATTRIBUTED = "-"  # calls with no organisation share one bucket on the guest limits (no call is unmetered)
_DAY_TTL_S, _MONTH_TTL_S = 3 * 86400, 40 * 86400

ORG_DAILY, ORG_MONTHLY, GLOBAL_DAILY, STORE_DOWN = "org_daily", "org_monthly", "global_daily", "store_unavailable"
GUEST_POOL_DAILY = "guest_pool_daily"

# The plain Turkish reason (and its English twin) shown where the AI step was skipped.
REASONS = {
    ORG_DAILY: ("bugünkü yapay zekâ kotası doldu", "today's AI quota is used up"),
    ORG_MONTHLY: ("bu ayki yapay zekâ kotası doldu", "this month's AI quota is used up"),
    GLOBAL_DAILY: ("hizmetin bugünkü yapay zekâ kapasitesi doldu", "the service's AI capacity for today is used up"),
    GUEST_POOL_DAILY: ("demo kullanımının bugünkü yapay zekâ kapasitesi doldu", "the demo's AI capacity for today is used up"),
    STORE_DOWN: ("kota doğrulanamadı", "the quota could not be checked"),
}
NOTES = {k: f"Yapay zekâ adımı atlandı ({tr}): şablon metin. / AI step skipped ({en}): template text."
         for k, (tr, en) in REASONS.items()}


class BudgetDenied(Exception):
    """The call may not be made. `reason` is one of the scope names above or `store_unavailable`."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def skip_note_tr(reason: str) -> str:
    """One plain Turkish line for where a reply stops or is replaced: no English half, no line break (it is sent as a
    single SSE `data:` line and shown as is)."""
    return f"Yapay zekâ adımı atlandı ({REASONS.get(reason, REASONS[STORE_DOWN])[0]})."


def skip_note(kinds: list[str], default: str) -> str:
    """The note for a skipped AI step: a budget stop says so (`budget:<reason>` in the skipped list), else `default`."""
    for kind in kinds:
        if kind.startswith("budget:"):
            return NOTES.get(kind[7:], NOTES[STORE_DOWN])
    return default


def reservation_amount(prompt_tokens: int, max_output_tokens: int | None) -> int:
    """The ONE definition of what a call holds: the prompt plus the output allowance (capped). `reserve` takes it and
    `check_available` (the pre-check of an endpoint that streams) tests it, so the two can never disagree."""
    return max(1, prompt_tokens + min(max_output_tokens or OUTPUT_RESERVE_CAP, OUTPUT_RESERVE_CAP))


def estimate_tokens(*parts: Any) -> int:
    """A conservative token estimate: 1 token per 3 characters (Turkish text tokenises worse than English)."""
    chars = 0
    for p in parts:
        if isinstance(p, str):
            chars += len(p)
        elif p:
            chars += sum(len(str(t.get("content", ""))) for t in p)  # a chat history: [{"role", "content"}]
    return math.ceil(chars / 3)


# ── stores ───────────────────────────────────────────────────────────────────

_RESERVE_LUA = """
local n, amount = #KEYS, tonumber(ARGV[1])
for i = 1, n do
  if tonumber(redis.call('GET', KEYS[i]) or '0') + amount > tonumber(ARGV[1 + i]) then return i end
end
for i = 1, n do
  redis.call('INCRBY', KEYS[i], amount)
  redis.call('EXPIRE', KEYS[i], tonumber(ARGV[1 + n + i]))
end
return 0
"""
_ADJUST_LUA = """
for i = 1, #KEYS do
  if redis.call('EXISTS', KEYS[i]) == 1 then
    if redis.call('INCRBY', KEYS[i], tonumber(ARGV[1])) < 0 then redis.call('SET', KEYS[i], 0, 'KEEPTTL') end
  end
end
return 1
"""


class MemoryStore:
    """Process-local counters. Every method runs without an await, so on one event loop each is atomic."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    async def reserve(self, keys: list[str], limits: list[int], amount: int) -> int:
        for i, key in enumerate(keys):
            if self.counts.get(key, 0) + amount > limits[i]:
                return i + 1
        for key in keys:
            self.counts[key] = self.counts.get(key, 0) + amount
        return 0

    async def adjust(self, keys: list[str], delta: int) -> None:
        for key in keys:
            if key in self.counts:
                self.counts[key] = max(0, self.counts[key] + delta)

    async def used(self, keys: list[str]) -> list[int]:
        return [self.counts.get(key, 0) for key in keys]


class RedisStore:
    def __init__(self, client: Any) -> None:
        self.client = client

    async def reserve(self, keys: list[str], limits: list[int], amount: int) -> int:
        ttls = [_MONTH_TTL_S if ":m:" in key else _DAY_TTL_S for key in keys]
        return int(await self.client.eval(_RESERVE_LUA, len(keys), *keys, amount, *limits, *ttls))

    async def adjust(self, keys: list[str], delta: int) -> None:
        await self.client.eval(_ADJUST_LUA, len(keys), *keys, delta)

    async def used(self, keys: list[str]) -> list[int]:
        return [int(v or 0) for v in await self.client.mget(keys)]


_MEMORY = MemoryStore()
# org id -> is_demo_guest (set once by the server, never changes). Bounded, least recently used out: every demo guest is a
# new org id, so an unbounded dict would grow for the life of the process. An evicted org is simply looked up again.
_GUEST: OrderedDict[str, bool] = OrderedDict()
_GUEST_MAX = 10_000


def _remember_guest(org: str, guest: bool) -> None:
    _GUEST[org] = guest
    _GUEST.move_to_end(org)
    while len(_GUEST) > _GUEST_MAX:
        _GUEST.popitem(last=False)


def reset_for_tests() -> None:
    _MEMORY.counts.clear()
    _GUEST.clear()


async def _store() -> Any:
    if not redis_enabled():
        return _MEMORY
    client = await get_redis()
    if client is None:  # Redis is expected here and not reachable: fail closed
        raise BudgetDenied(STORE_DOWN)
    return RedisStore(client)


async def _call(op: str, *args: Any) -> Any:
    """Run a store operation; any store failure is `store_unavailable` (counted, never "unlimited")."""
    store = await _store()
    try:
        return await getattr(store, op)(*args)
    except Exception as exc:
        if store is not _MEMORY:
            mark_unavailable(exc)
        logger.warning("LLM budget store failed (%s): the AI step is refused, not unlimited", type(exc).__name__)
        raise BudgetDenied(STORE_DOWN) from exc


# ── limits and keys ──────────────────────────────────────────────────────────

async def _is_guest(org: str) -> bool:
    """A throwaway demo workspace (Organization.is_demo_guest). Unknown org / unreadable row = guest (the lower cap)."""
    if org == UNATTRIBUTED:
        return True
    if org in _GUEST:
        _GUEST.move_to_end(org)
        return _GUEST[org]
    try:
        from app.database import session_factory
        from app.models.organization import Organization

        async with session_factory()() as db:  # type: ignore[no-untyped-call]
            row = await db.get(Organization, org)
        if row is None:
            return True
        guest = bool(row.is_demo_guest)
        _remember_guest(org, guest)
        return guest
    except Exception as exc:  # whatever the lookup raises, the lower (guest) limits apply: never a 500 from here
        logger.warning("LLM budget: guest lookup failed (%s), the guest limits apply", type(exc).__name__)
        return True


async def _plan(org_id: str | None) -> tuple[list[str], list[int], list[str]]:
    """The counters one call is held against: keys, their limits, and the scope name of each (for the denial)."""
    from app.config import get_settings
    from app.core.tenancy import get_current_tenant

    s = get_settings()
    org = org_id or get_current_tenant() or UNATTRIBUTED
    guest = await _is_guest(org)
    day, month = clock.business_today().isoformat(), clock.business_month()
    keys = [f"llmb:org:{org}:d:{day}", f"llmb:org:{org}:m:{month}", f"llmb:all:d:{day}"]
    limits = [
        s.llm_budget_guest_daily_tokens if guest else s.llm_budget_org_daily_tokens,
        s.llm_budget_guest_monthly_tokens if guest else s.llm_budget_org_monthly_tokens,
        s.llm_budget_global_daily_tokens,
    ]
    scopes = [ORG_DAILY, ORG_MONTHLY, GLOBAL_DAILY]
    if guest:  # the guests' own combined ceiling: they can never exhaust the capacity of real organisations
        keys.append(f"llmb:guests:d:{day}")
        limits.append(s.llm_budget_guest_pool_daily_tokens)
        scopes.append(GUEST_POOL_DAILY)
    return keys, limits, scopes


@dataclass
class Reservation:
    keys: list[str]
    amount: int
    done: bool = False

    async def _adjust(self, delta: int) -> None:
        if self.done:
            return
        self.done = True
        if delta:
            try:
                await _call("adjust", self.keys, delta)
            except BudgetDenied:  # the reservation stays counted: over-counting, never under-counting
                pass

    async def settle(self, actual_tokens: int) -> None:
        """The call finished: replace the reservation by what it really used (prompt + completion)."""
        await self._adjust(max(0, actual_tokens) - self.amount)

    async def charge(self, tokens: int) -> None:
        """The call failed after it may have reached the provider: count the prompt side only."""
        await self._adjust(min(max(0, tokens), self.amount) - self.amount)

    async def release(self) -> None:
        """Nothing was sent: give the whole reservation back."""
        await self._adjust(-self.amount)


async def reserve(org_id: str | None, prompt_tokens: int, max_output_tokens: int | None) -> Reservation:
    """Atomically reserve `reservation_amount(...)`. Raises `BudgetDenied` (nothing is added then)."""
    keys, limits, scopes = await _plan(org_id)
    amount = reservation_amount(prompt_tokens, max_output_tokens)
    denied = await _call("reserve", keys, limits, amount)
    if denied:
        reason = scopes[denied - 1]
        logger.warning("LLM budget: %s exhausted (limit %d tokens), the AI step is skipped", reason, limits[denied - 1])
        raise BudgetDenied(reason)
    return Reservation(keys, amount)


async def check_available(org_id: str | None, prompt_tokens: int = 0, max_output_tokens: int | None = None) -> None:
    """A non-reserving look (for an endpoint that must answer before it streams): raises `BudgetDenied` when the
    reservation this call would make (`reservation_amount`, the same as `reserve`) does not fit, or the store cannot
    be read. The prompt is only what the endpoint knows; a reservation that still fails later is the stream's to report."""
    keys, limits, scopes = await _plan(org_id)
    amount = reservation_amount(prompt_tokens, max_output_tokens)
    used = await _call("used", keys)
    for i, scope in enumerate(scopes):
        if used[i] + amount > limits[i]:
            raise BudgetDenied(scope)
