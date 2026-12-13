"""The per-request refusals `get_current_user` applies once it has loaded the user.

Moved out of `auth.py` (which is at its line ceiling) unchanged, together with the viewer's read check: each
takes what the one user query already returned, so none of them costs a round trip.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.viewer_scope import refuse_viewer_read as refuse_role_read
from app.models.user import User


def refuse_outside_allow_list(request: Request, user: User, enabled: bool | None, stored: str | None) -> None:
    """The organisation the user acts in may limit the addresses it can be acted in from.

    `enabled` / `stored` ride on the query that loaded the user (an outer join to the organisation):
    no extra round trip per request."""
    from app.core.client_ip import client_ip
    from app.services import ip_allowlist

    if not user.org_id or not enabled or ip_allowlist.exempt(request.url.path):
        return
    refusal = ip_allowlist.refusal_for(stored, client_ip(request))
    if refusal:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=refusal)


def refuse_viewer_read(request: Request, user: User, membership_role: str | None) -> None:
    """A read-only member reads only what `api/viewer_scope.py` lists. The role is the acting organisation's
    membership role, else `users.role` (the same reading `services/acting_role.py` gives)."""
    refuse_role_read(request, membership_role or str(getattr(user.role, "value", user.role)))


async def refuse_guest(request: Request, db: AsyncSession, user: User, is_guest: bool | None) -> None:
    """A demo guest reaches only what `services.demo_guest.GUEST_ALLOWED` lists, and nothing outside its own workspace."""
    if is_guest:
        from app.services import demo_guest

        await demo_guest.enforce(request, db, user.org_id)


def user_with_allow_list(*where: Any) -> Select[Any]:
    """User columns plus the acting organisation's allow-list fields, in one statement."""
    from app.models.organization import Organization, OrgMembership

    return (
        select(
            User, Organization.ip_whitelist_enabled, Organization.ip_whitelist, Organization.is_demo_guest,
            OrgMembership.role,
        )
        .outerjoin(Organization, Organization.id == User.org_id)
        .outerjoin(OrgMembership, (OrgMembership.user_id == User.id) & (OrgMembership.org_id == User.org_id))
        .where(*where)
    )
