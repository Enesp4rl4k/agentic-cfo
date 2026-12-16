"""
Stripe Billing API — subscription management endpoints.

Endpoints
---------
GET  /billing/plans                        → list all plans with features + prices
GET  /billing/subscription                 → current org subscription status
POST /billing/checkout                     → create Stripe Checkout session
POST /billing/portal                       → create Stripe Customer Portal session
POST /billing/cancel                       → cancel subscription (at period end)
POST /billing/webhook                      → Stripe webhook handler (no auth)
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user, require_role
from app.database import get_db
from app.models.organization import Organization
from app.models.user import User
from app.services.stripe_billing import PLANS, get_stripe_service

router = APIRouter(tags=["billing"])


# ── Request models ────────────────────────────────────────────────────────────

class CheckoutRequest(BaseModel):
    plan: str              # "starter" | "pro" | "enterprise"
    interval: str = "month"  # "month" | "year"
    success_url: str
    cancel_url: str


class CancelRequest(BaseModel):
    at_period_end: bool = True


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/billing/plans")
async def list_plans() -> dict[str, Any]:
    """
    List all available subscription plans with features and pricing.
    Public endpoint — no authentication required.
    """
    plans_out = []
    for _plan_id, cfg in PLANS.items():
        plans_out.append({
            "id": cfg.id,
            "name": cfg.name,
            "price_monthly_try": cfg.price_monthly_try,
            "price_yearly_try": cfg.price_yearly_try,
            "yearly_savings_pct": round(
                (1 - cfg.price_yearly_try / (cfg.price_monthly_try * 12)) * 100
            ),
            "max_orgs": cfg.max_orgs if cfg.max_orgs > 0 else None,
            "max_uploads_per_month": cfg.max_uploads_per_month if cfg.max_uploads_per_month > 0 else None,
            "max_users": cfg.max_users if cfg.max_users > 0 else None,
            "features": cfg.features,
        })

    return {"data": {"plans": plans_out, "checkout_available": _checkout_available()}, "error": None}


def _checkout_available() -> bool:
    """A payment provider is configured. Without one nobody is sent to a checkout that cannot complete."""
    return get_stripe_service().enabled


NO_PROVIDER_MESSAGE = "Ödeme şu an açık değil; plan değişikliği için bize yazın."


def _support_contact() -> str | None:
    from app.config import get_settings

    return get_settings().support_contact.strip() or None


@router.get("/billing/subscription")
async def get_subscription(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """The current organisation's plan. The plan comes from the one resolver (`usage_meter.get_org_subscription`),
    so this agrees with the upload gate, `GET /billing/usage` and `GET /org/me`."""
    from app.services.usage_meter import MeteringUnavailable, get_org_subscription, plan_limits

    org_id = str(user.org_id) if user.org_id else None
    org: Organization | None = None
    if org_id:
        org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
        if not org:
            raise HTTPException(status_code=404, detail="Şirket kaydı bulunamadı.")
        try:
            resolved = await get_org_subscription(org_id, db)
        except MeteringUnavailable as exc:
            raise HTTPException(status_code=503, detail="Plan bilgisi şu an okunamıyor; lütfen tekrar deneyin.") from exc
    else:
        resolved = {"plan": "free", "status": "inactive"}

    plan_id = resolved["plan"]
    plan_cfg = PLANS.get(plan_id)
    limits = plan_limits(plan_id)
    uploads = limits["uploads_per_month"]
    return {
        "data": {
            "plan": plan_id,
            "plan_name": str(limits["display_name"]),
            "status": resolved["status"],
            "stripe_customer_id": org.stripe_customer_id if org else None,
            "stripe_subscription_id": org.stripe_subscription_id if org else None,
            "period_end": org.subscription_period_end.isoformat() if org and org.subscription_period_end else None,
            "limits": {
                "max_uploads_per_month": None if uploads == -1 else uploads,
                "max_orgs": plan_cfg.max_orgs if plan_cfg else None,
                "max_users": plan_cfg.max_users if plan_cfg else None,
            },
            "features": plan_cfg.features if plan_cfg else [],
            "checkout_available": _checkout_available(),
            "support_contact": _support_contact(),
        },
        "error": None,
    }


@router.post("/billing/checkout")
async def create_checkout_session(
    body: CheckoutRequest,
    user: User = Depends(require_role("owner", "admin", "cfo")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Create a Stripe Checkout session for the given plan.
    Returns a redirect URL — the client should redirect to this URL.
    With no payment provider configured it refuses (503, Turkish, with the support contact when set).
    """
    if not _checkout_available():
        contact = _support_contact()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{NO_PROVIDER_MESSAGE} {contact}" if contact else NO_PROVIDER_MESSAGE,
        )
    if body.plan not in PLANS:
        raise HTTPException(
            status_code=400,
            detail=f"Geçersiz plan: '{body.plan}'. Geçerli planlar: {', '.join(PLANS)}",
        )

    org_id = str(user.org_id) if user.org_id else str(user.id)

    svc = get_stripe_service()
    result = await svc.create_checkout_session(
        user_id=str(user.id),
        org_id=org_id,
        plan=body.plan,
        interval=body.interval,
        success_url=body.success_url,
        cancel_url=body.cancel_url,
        customer_email=user.email,
    )

    if result.get("error") and not result.get("url"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ödeme sayfası şu an açılamadı; lütfen daha sonra tekrar deneyin.",
        )

    return {"data": result, "error": None}


@router.post("/billing/portal")
async def create_billing_portal(
    user: User = Depends(require_role("owner", "admin", "cfo")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Create a Stripe Customer Portal session.
    Users can manage payment methods, cancel, or change plans.
    """
    org_id = str(user.org_id) if user.org_id else None
    if not org_id:
        raise HTTPException(status_code=400, detail="Hesabınız bir şirkete bağlı değil.")

    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()

    if not org or not org.stripe_customer_id:
        raise HTTPException(
            status_code=404,
            detail="Stripe müşteri kaydı bulunamadı. Önce bir abonelik oluşturun.",
        )

    from app.config import get_settings
    settings = get_settings()
    frontend_url = getattr(settings, "frontend_url", "http://localhost:3000")
    return_url = f"{frontend_url}/billing"

    svc = get_stripe_service()
    portal = await svc.create_billing_portal_session(
        customer_id=org.stripe_customer_id,
        return_url=return_url,
    )

    if portal.get("error") and not portal.get("url"):
        raise HTTPException(status_code=503, detail=portal["error"])

    return {"data": portal, "error": None}


@router.post("/billing/cancel")
async def cancel_subscription(
    body: CancelRequest,
    user: User = Depends(require_role("owner", "admin", "cfo")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Cancel the organization's current subscription."""
    org_id = str(user.org_id) if user.org_id else None
    if not org_id:
        raise HTTPException(status_code=400, detail="Şirket kaydı bulunamadı.")

    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()

    if not org or not org.stripe_subscription_id:
        raise HTTPException(status_code=404, detail="Aktif abonelik bulunamadı.")

    svc = get_stripe_service()
    cancel_result = await svc.cancel_subscription(
        subscription_id=org.stripe_subscription_id,
        at_period_end=body.at_period_end,
    )

    return {"data": cancel_result, "error": None}


@router.post("/billing/webhook", include_in_schema=False)
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(alias="stripe-signature", default=""),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Stripe webhook endpoint — no authentication required.
    Stripe signs every request with a signature header.

    Register this URL in Stripe Dashboard:
    https://dashboard.stripe.com/webhooks
    → Add endpoint: https://yourdomain.com/api/v1/billing/webhook
    → Events: checkout.session.completed, customer.subscription.*,
               invoice.payment_failed
    """
    payload = await request.body()

    svc = get_stripe_service()
    event = svc.parse_webhook(payload=payload, signature=stripe_signature)

    if event is None:
        # If Stripe is not configured, return 200 to avoid Stripe retries
        # (dev/test environment)
        return {"received": True, "processed": False, "reason": "stripe not configured"}

    result = await svc.handle_webhook_event(event=event, db=db)
    return {"received": True, "processed": True, **result}


# ── Usage metering endpoints ──────────────────────────────────────────────────

@router.get("/billing/usage")
async def get_usage(
    user: User = Depends(get_current_user),
    db:   AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Return this month's usage summary for the current org.

    Response:
      {
        "org_id": "...",
        "plan": "pro",
        "plan_display": "Pro",
        "period": "2024-08",
        "resources": {
          "upload": {"used": 3, "limit": 5, "unlimited": false, "pct": 60.0},
          "agent_run": {...},
          "connector_sync": {...}
        },
        "allowed_agents": ["cfo", "risk", "audit"]
      }
    """
    from app.services.usage_meter import MeteringUnavailable, get_usage_summary

    org_id = str(user.org_id) if user.org_id else None
    if not org_id:
        raise HTTPException(status_code=400, detail="Hesabınız bir şirkete bağlı değil.")

    try:
        summary = await get_usage_summary(org_id, db)
    except MeteringUnavailable as exc:
        raise HTTPException(status_code=503, detail="Kullanım bilgisi şu an okunamıyor; lütfen tekrar deneyin.") from exc
    # Who to write to when this month's files are used up; None when the operator set no contact (nothing is invented).
    return {"data": {**summary, "support_contact": _support_contact()}, "error": None}


@router.get("/billing/check-limit/{resource}")
async def check_resource_limit(
    resource: str,
    user: User = Depends(get_current_user),
    db:   AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Check if the org can perform another action for the given resource.

    resource: "upload" | "agent_run" | "connector_sync"

    Returns:
      {"allowed": true/false, "plan": "...", "used": N, "limit": M}

    Use this for frontend gates before showing upload/run buttons.
    """
    from app.services.usage_meter import (
        MeteringUnavailable,
        get_monthly_usage,
        get_org_plan,
        plan_limits,
    )

    valid_resources = {"upload", "agent_run", "connector_sync"}
    if resource not in valid_resources:
        raise HTTPException(
            status_code=400,
            detail=f"Geçersiz kaynak. Geçerli değerler: {', '.join(sorted(valid_resources))}",
        )

    org_id = str(user.org_id) if user.org_id else None
    if not org_id:
        raise HTTPException(status_code=400, detail="Hesabınız bir şirkete bağlı değil.")

    try:
        plan_name = await get_org_plan(org_id, db)
        current   = await get_monthly_usage(org_id, resource, db)
    except MeteringUnavailable as exc:
        raise HTTPException(status_code=503, detail="Kullanım bilgisi şu an okunamıyor; lütfen tekrar deneyin.") from exc
    limits    = plan_limits(plan_name)
    limit_key = f"{resource}s_per_month"
    max_val   = limits.get(limit_key, -1)

    allowed = max_val == -1 or current < max_val

    return {
        "data": {
            "allowed":   allowed,
            "resource":  resource,
            "plan":      plan_name,
            "used":      current,
            "limit":     max_val,
            "unlimited": max_val == -1,
        },
        "error": None,
    }
