"""A company name sent to the API: trimmed, and a name of only spaces is refused in plain Turkish."""
from __future__ import annotations

from fastapi import HTTPException

from app.services.org_provisioning import InvalidOrgName, clean_org_name


def org_name_or_422(value: str | None) -> str:
    try:
        return clean_org_name(value)
    except InvalidOrgName as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
