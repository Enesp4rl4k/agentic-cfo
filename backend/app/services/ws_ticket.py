"""One-time tickets that open a WebSocket.

A browser cannot set an Authorization header on a WebSocket, and the session
token must not travel in the URL: the reverse proxy's access log records the
URI, and browser history and intermediaries keep it. The page asks for a ticket
over an authenticated HTTP call (`POST /ws/ticket`, normal Authorization header)
and puts only the ticket in the socket URL.

A ticket is
  * random and opaque (256 bits); only its SHA-256 is stored, so a dump of the
    store holds nothing that can be presented;
  * valid for `TTL_SECONDS` and for one use: consuming deletes it atomically
    (Redis GETDEL, so two workers cannot both win; without Redis, a pop on the
    in-process dict, which no `await` interrupts);
  * bound to the user, the organisation, the token version, the expiry of the
    access token it was asked for with (a socket never outlives the session
    that opened it) and a purpose
    (`ws:alerts` or `ws:chat`) fixed when it was issued. A ticket presented for
    another purpose is consumed and refused: it is burned, not retried.

Without Redis the store is per process, so a ticket opens a socket only on the
worker that issued it. Production runs with Redis (the preflight refuses
DISABLE_REDIS); a single-process dev server needs nothing.

Tickets are never logged.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import time
from dataclasses import dataclass

from redis import exceptions as redis_exc

from app.core import redis_client
from app.core.redis_client import get_redis

TTL_SECONDS = 30
# The broker being unreachable: redis-py's errors are not the builtins of the same name (and OSError covers both).
_BROKER_DOWN = (OSError, redis_exc.ConnectionError, redis_exc.TimeoutError, redis_exc.BusyLoadingError)
PURPOSES = frozenset({"ws:alerts", "ws:chat"})
_PREFIX = "wsticket:"
_MAX_LOCAL = 10_000

# digest -> (expires_at monotonic, payload json)
_local: dict[str, tuple[float, str]] = {}


@dataclass(frozen=True)
class WsGrant:
    """Who a consumed ticket stands for, as it was when the ticket was issued."""

    user_id: str
    org_id: str | None
    token_version: int
    expires_at: int  # unix seconds: the issuing access token's own `exp`


class TicketRefused(Exception):
    """The company the ticket would be bound to is being erased or was erased: no ticket."""


def _digest(ticket: str) -> str:
    return _PREFIX + hashlib.sha256(ticket.encode("utf-8")).hexdigest()


def _prune(now: float) -> None:
    for key in [k for k, (exp, _) in _local.items() if exp <= now]:
        _local.pop(key, None)
    while len(_local) >= _MAX_LOCAL:  # oldest first; dicts keep insertion order
        _local.pop(next(iter(_local)), None)


async def issue(user_id: str, org_id: str | None, token_version: int, purpose: str, expires_at: int) -> str:
    if purpose not in PURPOSES:
        raise ValueError("unknown WebSocket ticket purpose")
    from app.services.privacy.tombstone import redis_write_allowed

    if org_id and not await redis_write_allowed(org_id):  # an erased or erasing company gets no ticket
        raise TicketRefused
    ticket = secrets.token_urlsafe(32)
    key = _digest(ticket)
    payload = json.dumps(
        {"u": str(user_id), "o": str(org_id) if org_id else None, "v": int(token_version or 0), "p": purpose, "x": int(expires_at)}
    )
    redis = await get_redis()
    if redis is not None:
        try:
            await redis.set(key, payload, ex=TTL_SECONDS)
            return ticket
        except _BROKER_DOWN as exc:  # broker blip: this worker can still honour its own ticket
            redis_client.mark_unavailable(exc)
    now = time.monotonic()
    _prune(now)
    _local[key] = (now + TTL_SECONDS, payload)
    return ticket


async def _take(key: str) -> str | None:
    """Atomically remove and return the stored payload, or None."""
    redis = await get_redis()
    if redis is not None:
        try:
            raw = await redis.getdel(key)
            if raw is not None:
                return raw if isinstance(raw, str) else raw.decode("utf-8")
        except _BROKER_DOWN as exc:  # fail closed: a miss in the local store refuses the ticket
            redis_client.mark_unavailable(exc)
    entry = _local.pop(key, None)  # no await between the lookup and the removal
    if entry is not None and entry[0] > time.monotonic():
        return entry[1]
    return None


async def consume(ticket: str | None, purpose: str) -> WsGrant | None:
    """The grant a valid, unused ticket for `purpose` stands for, or None. Single use."""
    if not ticket or not isinstance(ticket, str) or len(ticket) > 128 or purpose not in PURPOSES:
        return None
    raw = await _take(_digest(ticket))
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        if data["p"] != purpose:
            return None
        return WsGrant(user_id=str(data["u"]), org_id=data["o"], token_version=int(data["v"]), expires_at=int(data["x"]))
    except (ValueError, KeyError, TypeError):
        return None


def reset_local() -> None:
    """Tests only."""
    _local.clear()
