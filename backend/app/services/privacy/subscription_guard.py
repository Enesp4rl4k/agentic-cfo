"""An organisation with a paid subscription is not erased until the subscription is cancelled (follow-up of the review of #167).

Erasing a company deletes its rows, including `billing_subscriptions` and the Stripe ids on the organisation row. Nothing in
the erasure cancels the subscription AT STRIPE, and once the ids are gone the product can no longer find it: an erased
company would keep being charged. Payments are not live today (no Stripe key in production), so this is the safe minimum:

* `active_paid_subscription` reads the two places a subscription is recorded (the organisation row, written by the Stripe
  webhook, and `billing_subscriptions`) and returns the one that can still bill the company, or None;
* the erasure refuses to start while there is one: at the request, at the owner's confirmation, at the operator's
  scheduling (HTTP 409 with the step to take), and again in the executor right before the destructive step (a subscription
  may begin during the cooling-off window), where the request is `blocked: active_subscription` and the operators are alerted;
* a PLATFORM OPERATOR may override it, per request (`override_active_subscription` on the operator endpoint), after cancelling
  in Stripe by hand or after deciding the record is stale. The override is written into the `erasure` decision record the
  schedule step makes (`after.subscription_override`), and the executor honours it only when that decision names a platform
  operator: nobody else can set it, and the decision record is append-only evidence of who overrode it and when.

What counts as "can still bill": a status of `active`, `trialing` or `past_due` (Stripe keeps retrying a past-due invoice)
together with a Stripe subscription id or a plan other than `free`. A cancelled, inactive or free record does not block.
A subscription set to end at the period end (`cancel_at_period_end`) still blocks until Stripe reports it deleted: the
last paid period is running and the record only flips on the webhook.

FOLLOW-UP (not built, deliberately): automatic cancellation. The place for it is `before_erasure` below, between the check
and the destructive step: call `StripeService.cancel_subscription(subscription_id, at_period_end=False)`
(app/services/stripe_billing.py), treat anything but `cancelled: True` as a block, and record the cancellation in the
erasure's proof counts. It needs a live Stripe account to test (idempotency, a subscription already cancelled, a customer
with several subscriptions, Stripe being down), which does not exist yet, so this module never calls the Stripe API.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision import Decision, DecisionKind
from app.models.organization import Organization
from app.models.usage_event import BillingSubscription

BILLING_STATUSES = frozenset({"active", "trialing", "past_due"})
FREE_PLANS = frozenset({"", "free", "pilot"})  # "pilot": granted by an operator invite, never billed
BLOCKED_REASON = "active_subscription"  # the fixed code on a blocked request (`blocked_reason`)
OVERRIDE_KEY = "subscription_override"

OPERATOR_STEP = (
    "Stripe panelinde (Customers > Subscriptions) bu şirketin aboneliğini hemen iptal edin, abonelik durumunun "
    "güncellendiğini doğrulayın (organizasyon kaydı `cancelled` olmalı) ve silmeyi yeniden başlatın; ayrıntı: "
    "docs/ops/runbooks/offboard-and-erasure.md. İptal edilmeden silinen bir şirket faturalanmaya devam edebilir."
)
OWNER_MESSAGE = (
    "Bu şirketin etkin bir ücretli aboneliği var; silme, abonelik iptal edilmeden başlatılamaz (aksi halde silinen şirket "
    "faturalanmaya devam edebilir). Önce aboneliği iptal edin: Faturalama sayfasında \"Aboneliği yönet\"e basın "
    "(İngilizce arayüzde Billing > Manage subscription; Stripe müşteri portalı açılır), aboneliği orada dönem sonunda değil "
    "hemen iptal edin, durumun 'iptal' olduğunu görün ve silme talebini yeniden verin. Sorun yaşarsanız platform operatörüne "
    "başvurun."
)


@dataclass(frozen=True)
class ActiveSubscription:
    source: str  # "organizations" | "billing_subscriptions"
    plan: str
    status: str
    stripe_subscription_id: str | None


def _paid(plan: str | None, stripe_id: str | None) -> bool:
    return bool(stripe_id) or (plan or "").strip().lower() not in FREE_PLANS


async def active_paid_subscription(db: AsyncSession, org_id: str) -> ActiveSubscription | None:
    """The subscription record of this organisation that can still bill it, or None. Reads only."""
    org = await db.get(Organization, org_id)
    if org is not None and (org.subscription_status or "").lower() in BILLING_STATUSES and _paid(
            org.subscription_plan, org.stripe_subscription_id):
        return ActiveSubscription("organizations", org.subscription_plan or "", org.subscription_status or "",
                                  org.stripe_subscription_id)
    rows = (await db.execute(select(BillingSubscription).where(BillingSubscription.org_id == org_id))).scalars().all()
    for row in rows:
        if (row.status or "").lower() in BILLING_STATUSES and _paid(row.plan, row.stripe_subscription_id):
            return ActiveSubscription("billing_subscriptions", row.plan or "", row.status or "", row.stripe_subscription_id)
    return None


async def override_recorded(db: AsyncSession, request_id: str, org_id: str) -> bool:
    """True when a PLATFORM OPERATOR's decision for this erasure request says the subscription check is overridden."""
    decisions = (await db.execute(select(Decision).where(
        Decision.org_id == org_id, Decision.kind == DecisionKind.ERASURE.value,
        Decision.target_type == "org_erasure_request", Decision.target_id == request_id))).scalars().all()
    for decision in decisions:
        after: Any = decision.after
        if isinstance(after, dict) and after.get(OVERRIDE_KEY) is True and after.get("acting_role") == "platform_operator":
            return True
    return False


async def before_erasure(db: AsyncSession, request_id: str, org_id: str) -> ActiveSubscription | None:
    """What the executor calls right before the destructive step: the subscription that blocks it, or None to go ahead.

    FOLLOW-UP: an automatic cancellation at Stripe would go here (see the module docstring); today it only checks."""
    found = await active_paid_subscription(db, org_id)
    if found is None or await override_recorded(db, request_id, org_id):
        return None
    return found
