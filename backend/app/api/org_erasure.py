"""KVKK Md. 7 / GDPR Art. 17 — erase a whole organisation: request, confirm, cooling-off, cancel.

  POST /compliance/org-erasure/request               owner | admin of the org
  POST /compliance/org-erasure/{request_id}/confirm  owner of the org
  POST /compliance/org-erasure/{request_id}/cancel   owner of the org, or a platform operator
  POST /compliance/operator/org-erasure              platform operator, on a verified request, with the typed phrase

An organisation with an active paid subscription is NOT erased until the subscription is cancelled in Stripe (409 at the
request, the confirmation and the operator's scheduling, and `blocked: active_subscription` in the executor); only a
platform operator can override it, per request, and the override is recorded (`app.services.privacy.subscription_guard`).

Request records the intent and returns the phrase the owner must type back; nothing is touched. Confirm re-checks
the role, the organisation and the phrase and SCHEDULES the erasure: the destructive step runs after the cooling-off
window (ERASURE_COOLING_OFF_DAYS, default 7) in the scheduler (`app.services.privacy.erasure_flow.execute_due`), and
the owner can cancel until then. With the window set to 0 confirm runs it at once. The step itself is
`app.services.org_erasure.erase_org` (one transaction, hash-chained proof). Every step leaves an `erasure` decision
record. The role is the caller's *membership* role in the organisation they are acting in, not `users.role`: that
column is one global value, and an accountant who owns their own firm must not be able to erase a client's. An
ordinary member, analyst, viewer or accountant gets 403; another organisation's request id gets 404
(`app.api.access.ensure_tenant`).

`mode` defaults to `anonymise`; `hard_delete` is opt-in. See the service module docstring for the unresolved
retention question (plan G19).
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import ensure_tenant, is_platform_operator, require_platform_operator
from app.api.auth import get_current_user
from app.config import get_settings
from app.core.turkish import fold
from app.database import get_db
from app.models.erasure_record import OrgErasureRecord, OrgErasureRequest
from app.models.in_app_notification import InAppNotification
from app.models.organization import Organization, OrgMembership
from app.models.user import User
from app.services.org_erasure import hash_id
from app.services.privacy import erasure_flow, subscription_guard

router = APIRouter()
logger = logging.getLogger(__name__)

REQUEST_TTL = erasure_flow.REQUEST_TTL
REQUESTERS = frozenset({"owner", "admin"})
CONFIRMERS = frozenset({"owner"})
NOT_FOUND = "Kayıt bulunamadı."


class OrgErasureBody(BaseModel):
    mode: Literal["anonymise", "hard_delete"] = "anonymise"


class OrgErasureConfirm(BaseModel):
    confirmation_phrase: str


class OperatorErasureBody(BaseModel):
    org_id: str
    mode: Literal["anonymise", "hard_delete"] = "anonymise"
    # The ticket or case number under which the data subject's identity and authority were verified; never a name.
    verification_ref: str = Field(min_length=3, max_length=100)
    # The same phrase the owner types (`ERASE <slug>`): a deliberate, second act, not a stray call. Required.
    confirmation_phrase: str = Field(min_length=1, max_length=200)
    # Erase although the organisation still has an active paid subscription: only after cancelling it in Stripe by hand or
    # deciding the record is stale (docs/ops/runbooks/offboard-and-erasure.md). Recorded in the `erasure` decision.
    override_active_subscription: bool = False


def _require_mode_allowed(mode: str) -> None:
    """`hard_delete` is off until ORG_ERASURE_HARD_DELETE_ENABLED is set (plan G19)."""
    if mode == "hard_delete" and not get_settings().org_erasure_hard_delete_enabled:
        raise HTTPException(
            status_code=422,
            detail="hard_delete bu sunucuda etkin değil (ORG_ERASURE_HARD_DELETE_ENABLED); "
                   "yalnızca 'anonymise' kullanılabilir.",
        )


def _phrase(slug: str) -> str:
    """The operator's phrase (a platform person working from the runbook): `ERASE <slug>`."""
    return f"ERASE {slug}"


def _owner_phrase(org: Organization) -> str:
    """What the owner types to confirm, in Turkish and in words they know: the company's own name ("SİL" for a name too short to be a check)."""
    name = (org.name or "").strip()
    return name if len(name) >= 3 else "SİL"


def _owner_confirms(typed: str, org: Organization) -> bool:
    """Case and Turkish letters do not decide (i/İ/ı); the words do."""
    return fold(typed.strip()) == fold(_owner_phrase(org))


async def _refuse_while_subscribed(db: AsyncSession, org_id: str, *, operator: bool = False) -> None:
    """409 with the step to take while the organisation has an active paid subscription (`privacy.subscription_guard`)."""
    found = await subscription_guard.active_paid_subscription(db, org_id)
    if found is None:
        return
    logger.info("org erasure refused: active paid subscription (%s)", found.source)
    raise HTTPException(
        status_code=409,
        detail=(subscription_guard.OPERATOR_STEP + " İstisna gerekiyorsa isteğe `override_active_subscription: true` ekleyin."
                if operator else subscription_guard.OWNER_MESSAGE),
    )


_ROLE_NAMES = {"owner": "şirket sahibi", "admin": "yönetici", "platform_operator": "platform operatörü"}


async def _require(db: AsyncSession, user: User, allowed: frozenset[str]) -> str:
    role = None
    if user.org_id:
        role = (await db.execute(
            select(OrgMembership.role).where(
                OrgMembership.user_id == str(user.id), OrgMembership.org_id == str(user.org_id)
            )
        )).scalar_one_or_none()
    if role not in allowed:
        raise HTTPException(
            status_code=403,
            detail="Şirket verisini silmek için "
            + " ya da ".join(sorted(_ROLE_NAMES.get(r, r) for r in allowed))
            + " yetkisi gerekli.",
        )
    return str(user.org_id)


def _scheduled(req: OrgErasureRequest) -> dict[str, Any]:
    when = req.execute_after.isoformat() if req.execute_after else None
    return {
        "data": {
            "request_id": req.id, "status": req.status, "mode": req.mode, "execute_after": when,
            "cancellable": True, "irreversible": True,
            "note": "Nothing has been erased. The erasure runs when the cooling-off ends; the owner can cancel until then.",
        },
        "error": None,
    }


@router.post("/compliance/org-erasure/request")
async def request_org_erasure(
    body: OrgErasureBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Step 1: record the request. Deletes nothing."""
    org_id = await _require(db, current_user, REQUESTERS)
    _require_mode_allowed(body.mode)
    org = await db.get(Organization, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    await _refuse_while_subscribed(db, org_id)
    now = datetime.now(UTC)
    # A second press on "request" is not a second request: the one still waiting for its confirmation is the answer.
    waiting = (await db.execute(
        select(OrgErasureRequest).where(
            OrgErasureRequest.target_org_id == org_id, OrgErasureRequest.scope == "org",
            OrgErasureRequest.status == erasure_flow.PENDING, OrgErasureRequest.mode == body.mode,
            OrgErasureRequest.requested_by_user_id == str(current_user.id),
        ).order_by(OrgErasureRequest.requested_at.desc())
    )).scalars().all()
    for old in waiting:
        stamp = old.expires_at if old.expires_at.tzinfo else old.expires_at.replace(tzinfo=UTC)
        if stamp > now:
            return _asked(old, org)
    req = OrgErasureRequest(
        target_org_id=org_id, org_hash=hash_id("org", org_id), mode=body.mode, status="pending",
        requested_by_user_id=str(current_user.id),
        requested_by_hash=hash_id("user", str(current_user.id)),
        requested_at=now, expires_at=now + REQUEST_TTL,
    )
    db.add(req)
    await db.commit()
    logger.info("org erasure requested: request=%s mode=%s", req.id, body.mode)
    return _asked(req, org)


def _asked(req: OrgErasureRequest, org: Organization) -> dict[str, Any]:
    window = erasure_flow.cooling_off("owner")
    return {
        "data": {
            "request_id": req.id, "status": "pending", "mode": req.mode,
            "expires_at": req.expires_at.isoformat(),
            "confirmation_phrase": _owner_phrase(org),
            "irreversible": True,
            "cooling_off_days": window.days,
            "note": "The organisation owner must confirm with the phrase. Nothing is erased yet. An active paid "
                    "subscription must be cancelled first: the erasure does not start while one is active.",
        },
        "error": None,
    }


@router.post("/compliance/org-erasure/{request_id}/confirm")
async def confirm_org_erasure(
    request_id: str,
    body: OrgErasureConfirm,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Step 2: the owner confirms; the erasure is scheduled (or runs now when there is no cooling-off)."""
    await _require(db, current_user, CONFIRMERS)
    req = await db.get(OrgErasureRequest, request_id)
    if req is None or req.scope != "org":
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    ensure_tenant(current_user, org_id=req.target_org_id)
    _require_mode_allowed(req.mode)
    if req.status != erasure_flow.PENDING:
        raise HTTPException(status_code=409, detail=f"Talep durumu: {req.status}.")
    now = datetime.now(UTC)
    expires = req.expires_at if req.expires_at.tzinfo else req.expires_at.replace(tzinfo=UTC)
    if expires < now:
        req.status = erasure_flow.EXPIRED
        await db.commit()
        raise HTTPException(status_code=409, detail="Talebin süresi doldu; yeniden talep edin.")
    org = await db.get(Organization, str(req.target_org_id))
    if org is None or not _owner_confirms(body.confirmation_phrase, org):
        raise HTTPException(status_code=422, detail="Onay ifadesi eşleşmiyor.")
    await _refuse_while_subscribed(db, str(req.target_org_id))

    run_now = await erasure_flow.schedule(
        db, req, confirmed_by_hash=hash_id("user", str(current_user.id)), decided_by=str(current_user.id),
        role="owner", now=now)
    await db.commit()
    if not run_now:
        return _scheduled(req)
    outcome = await erasure_flow.run_request(db, req)
    if outcome.get("claimed") is False:  # cancelled or taken by the executor between confirm and run
        raise HTTPException(status_code=409, detail=f"Talep durumu: {outcome['status']}.")
    if outcome.get("reason") == subscription_guard.BLOCKED_REASON:  # a subscription began between the check and the run
        raise HTTPException(status_code=409, detail=subscription_guard.OWNER_MESSAGE)
    await db.refresh(req)
    record = await db.get(OrgErasureRecord, req.record_id) if req.record_id else None
    logger.info("org erasure executed: request=%s mode=%s", req.id, req.mode)
    return {
        "data": {
            "request_id": req.id, "status": req.status, "mode": req.mode,
            "already_erased": bool(outcome.get("already_erased")),
            "record": None if record is None else {
                "seq": record.seq, "record_hash": record.record_hash, "org_hash": record.org_hash,
                "executed_at": record.executed_at.isoformat(), "counts": record.counts,
            },
        },
        "error": None,
    }


def _cannot_cancel(status: str) -> str:
    if status in (erasure_flow.EXECUTING, erasure_flow.CLEANUP_PENDING):
        return "Silme işlemi çalıştı veya çalışıyor (veriler silindi, kalan temizlik sürüyor); iptal edilemez."
    return f"Talep durumu: {status}; iptal edilemez."


@router.post("/compliance/org-erasure/{request_id}/cancel")
async def cancel_org_erasure(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Stop a pending or scheduled erasure: the organisation's owner, or a platform operator."""
    req = await db.get(OrgErasureRequest, request_id)
    operator = is_platform_operator(current_user.email, get_settings().platform_operator_emails)
    if req is None or req.scope != "org":
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    if not operator:
        await _require(db, current_user, CONFIRMERS)
        ensure_tenant(current_user, org_id=req.target_org_id)
    try:
        await erasure_flow.cancel(
            db, req, by_hash=hash_id("user", str(current_user.id)), decided_by=str(current_user.id),
            role="platform_operator" if operator else "owner")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=_cannot_cancel(str(exc))) from exc
    await db.commit()
    return {"data": {"request_id": req.id, "status": req.status}, "error": None}


@router.post("/compliance/operator/org-erasure")
async def operator_schedule_org_erasure(
    body: OperatorErasureBody,
    operator: User = Depends(require_platform_operator),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The platform operator schedules an erasure on a verified request. Needs the typed confirmation phrase and a
    verification reference; the `erasure` decision record names the operator (`decided_by`, `acting_role`). The
    cooling-off is never skipped (the owner flow's window, at least a day): the organisation's owner is told in the
    product and can cancel until it ends. It is still ONE person acting; a second-person approval is not built."""
    _require_mode_allowed(body.mode)
    org = await db.get(Organization, body.org_id)
    if org is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    if body.confirmation_phrase.strip() != _phrase(org.slug):
        raise HTTPException(status_code=422, detail="Onay ifadesi eşleşmiyor.")
    if not body.override_active_subscription:
        await _refuse_while_subscribed(db, body.org_id, operator=True)
    now = datetime.now(UTC)
    who = hash_id("user", str(operator.id))
    req = OrgErasureRequest(
        target_org_id=body.org_id, org_hash=hash_id("org", body.org_id), mode=body.mode, status=erasure_flow.PENDING,
        requested_by_user_id=str(operator.id), requested_by_hash=who, requested_at=now, expires_at=now + REQUEST_TTL,
        initiated_by="operator", verification_ref=body.verification_ref.strip(),
    )
    db.add(req)
    await db.flush()
    await erasure_flow.schedule(
        db, req, confirmed_by_hash=who, decided_by=str(operator.id), role="platform_operator", now=now,
        subscription_override=body.override_active_subscription)
    db.add(InAppNotification(
        org_id=body.org_id, level="warning", domain="privacy", source="org_erasure", action="escalate",
        message="Şirket verisinin silinmesi platform operatörü tarafından planlandı; "
                f"{req.execute_after:%Y-%m-%d %H:%M} UTC'den sonra yapılır. Sahip, o zamana kadar "
                "Ayarlar > Veri ve gizlilik bölümünden iptal edebilir.",
    ))
    await db.commit()
    logger.info("org erasure scheduled by operator: request=%s mode=%s", req.id, body.mode)
    return _scheduled(req)
