"""Who is on the other end of a WebSocket.

A browser cannot set an Authorization header on a WebSocket, and the session
token must not sit in the URL (the proxy's access log records it). The page
first asks `POST /ws/ticket` for a one-time ticket (`services/ws_ticket`) and
opens the socket with `?ticket=`. Both WebSocket routes used to treat
authentication as optional: `/ws/alerts/{org_id}` let a caller with no token
subscribe to any organisation's live alerts, and `/ws/chat` took no token at all
and built its prompt from whatever `job_id` / `org_id` the client named. The
route walk in `tests/test_route_access.py` only looked at HTTP routes, so neither
showed up.

The rules here are the HTTP ones from `api/auth.get_current_user`: a user that
exists, is active and verified, and whose token version is the one the ticket
was issued under (a password reset ends the ticket's authority too).
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import wall_now
from app.database import session_factory
from app.models.user import User
from app.services import email_verification, ws_ticket
from app.services.ws_ticket import WsGrant

# RFC 6455 "policy violation": the server will not talk to this client.
REFUSED = 1008
# The one refusal a page may answer by reconnecting: the access token the socket was opened with ran out.
SESSION_EXPIRED = "session_expired"


def now_epoch() -> float:
    """Seconds since the epoch on the wall clock, the one a signed token's `exp` is stamped and checked against
    (`create_access_token` uses `wall_now`): never the pinned test clock, which would call a fresh token expired."""
    return wall_now().timestamp()


def expired(expires_at: int | float | None) -> bool:
    """Whether the session a socket was opened under has ended. A missing expiry counts as ended."""
    return not expires_at or float(expires_at) <= now_epoch()


async def user_for_grant(db: AsyncSession, grant: WsGrant | None) -> User | None:
    """The active user a ticket grant names, or None.

    The organisation is compared with the user's *current* one: a user who
    switched company after asking for the ticket does not get the old company's feed.
    """
    if grant is None or expired(grant.expires_at):
        return None
    user = await db.get(User, grant.user_id)
    if (
        user is None or not user.is_active or int(user.token_version or 0) != grant.token_version
        or not email_verification.is_verified(user)
        or (str(user.org_id) if user.org_id else None) != grant.org_id
    ):
        return None
    return user


async def still_acting_in(user_id: str, org_id: str, ip: str | None = None) -> bool:
    """Whether `user_id` is still active, still acting in `org_id` and still a member of it.

    A socket authenticates once, at connect. Leaving the company (removal) or
    switching to another must end the live feed, so long-lived sockets ask again. With `ip`, the
    organisation's IP allow-list is asked again too (a list enabled after the connect ends the feed).
    """
    from sqlalchemy import select

    from app.models.organization import OrgMembership

    async with session_factory()() as db:
        user = await db.get(User, str(user_id))
        if user is None or not user.is_active or not user.org_id or str(user.org_id) != str(org_id):
            return False
        if ip is not None:
            from app.services import ip_allowlist

            if await ip_allowlist.org_refusal(db, str(org_id), ip):
                return False
        has_row = (
            await db.execute(
                select(OrgMembership.id).where(
                    OrgMembership.user_id == str(user_id), OrgMembership.org_id == str(org_id)
                )
            )
        ).first()
        has_any = (await db.execute(select(OrgMembership.id).where(OrgMembership.user_id == str(user_id)))).first()
        # A user with no membership rows at all is a pre-membership account: their column is all there is.
        return has_row is not None or has_any is None


async def websocket_caller(
    ticket: str | WsGrant | None, ip: str | None = None, *, purpose: str = "ws:alerts"
) -> User | None:
    """Spend a one-time `ticket` (or, for a socket already open, re-check its `WsGrant`) and return its user.

    Not a `Depends(get_db)`: a dependency's session would stay open for as long
    as the socket does, holding a pooled connection per idle browser tab.
    """
    grant = ticket if isinstance(ticket, WsGrant) else await ws_ticket.consume(ticket, purpose)
    if grant is None:
        return None
    async with session_factory()() as db:
        user = await user_for_grant(db, grant)
        if user is not None and ip is not None and user.org_id:
            from app.services import ip_allowlist

            # The organisation's IP allow-list applies to its live feeds too (connect and every message).
            if await ip_allowlist.org_refusal(db, str(user.org_id), ip):
                return None
        if user is not None:
            db.expunge(user)
            # The expiry travels with the user to the handler, which asks again (`expired`) as it goes.
            user.ws_expires_at = grant.expires_at  # type: ignore[attr-defined]
        return user
