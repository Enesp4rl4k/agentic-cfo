"""
Usage Metering Service — plan limit enforcement.

Architecture
------------
- UsageMeter: stateless service, reads from DB, writes usage events
- check_and_increment: atomic check + record — call before each billable action
- get_usage_summary: for /billing/usage endpoint
- Graceful degradation: if org has no subscription → free plan limits apply

Billable resources
------------------
  "upload"      → POST /upload (file upload + analysis)
  "agent_run"   → any C-Suite kernel call (CTO, CMO, CHRO, COO, Audit, Compliance)
  "connector_sync" → OAuth connector sync

Plan limits (mirrors PLANS in stripe_billing.py)
------------------------------------------------
  free:       3 uploads/month
  pilot:      PILOT_UPLOADS_PER_MONTH (default 100), set on a company created by a pilot invite
  starter:    5 uploads/month, CFO only (no C-Suite kernels)
  pro:        unlimited uploads, all agents
  enterprise: unlimited everything

Usage is tracked per (org_id, resource, month).
Events older than 90 days are pruned by the nightly scheduler.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from app.core.clock import business_month, business_month_start_utc

logger = logging.getLogger(__name__)


class MeteringUnavailable(RuntimeError):
    """The usage meter could not be read: the database failed (not "the table is not migrated yet"). A limit check
    that cannot count must not read that as "0 used" (an org at its limit would upload without bound) nor the plan
    as "free": the caller refuses the upload (HTTP 503). The message is fixed (no id, no figure)."""

    def __init__(self) -> None:
        super().__init__("usage meter unavailable")


def _table_missing(exc: BaseException) -> bool:
    """True for "the usage tables do not exist yet" (a development SQLite schema, a migration still pending): the one
    soft case. SQLite says `no such table`; PostgreSQL reports SQLSTATE 42P01 (`UndefinedTable`)."""
    orig = getattr(exc, "orig", exc)
    if getattr(orig, "sqlstate", None) == "42P01" or getattr(orig, "pgcode", None) == "42P01":
        return True
    text_ = str(orig).lower()
    return "no such table" in text_ or ("relation" in text_ and "does not exist" in text_)


def _unavailable(site: str, exc: BaseException) -> MeteringUnavailable:
    """A real database failure on a read that decides a limit: WARNING (type only), counted; the error to raise."""
    from app.core import degraded

    logger.warning("UsageMeter: %s failed (%s): refusing instead of guessing", site, type(exc).__name__)
    degraded.report(f"usage_meter.{site}", exc)
    return MeteringUnavailable()


def _guard(db: Any) -> Any:
    """A SAVEPOINT around one metering statement: if it fails, only the savepoint is rolled back. Postgres aborts the
    whole transaction on a failed statement, which would make every later statement of the session fail (the plan
    read as "free", the count as 0: an unlimited upload); a plain rollback instead would discard the caller's own
    uncommitted work (the caller's objects expire and its next attribute read breaks)."""
    return db.begin_nested()


# ── Plan limit definitions ─────────────────────────────────────────────────────

PLAN_LIMITS: dict[str, dict[str, Any]] = {
    "free": {
        "uploads_per_month":    3,
        "agent_runs_per_month": 0,    # no C-Suite kernels on free
        "allowed_agents": ["cfo"],    # CFO pipeline only
        "display_name": "Ücretsiz",
    },
    "pilot": {   # a company created by a pilot invite; the upload figure is the PILOT_UPLOADS_PER_MONTH setting
        "uploads_per_month":    100,
        "agent_runs_per_month": 0,
        "allowed_agents": ["cfo"],
        "display_name": "Pilot",
    },
    "starter": {
        "uploads_per_month":    5,
        "agent_runs_per_month": 10,
        "allowed_agents": ["cfo", "risk", "audit"],
        "display_name": "Starter",
    },
    "pro": {
        "uploads_per_month":    -1,   # unlimited
        "agent_runs_per_month": -1,
        "allowed_agents": "*",        # all agents
        "display_name": "Pro",
    },
    "enterprise": {
        "uploads_per_month":    -1,
        "agent_runs_per_month": -1,
        "allowed_agents": "*",
        "display_name": "Enterprise",
    },
}

def plan_limits(plan_name: str) -> dict[str, Any]:
    """The limits of a plan; an unknown name is "free". The pilot upload figure is read from the settings here (not at
    import), so that the operator's value and a test's override both apply."""
    limits = PLAN_LIMITS.get(plan_name, PLAN_LIMITS["free"])
    if plan_name == "pilot":
        from app.config import get_settings

        limits = {**limits, "uploads_per_month": get_settings().pilot_uploads_per_month}
    return limits


# Agents that require at least "pro" plan
PRO_ONLY_AGENTS = {"cto", "cmo", "coo", "chro", "ceo", "compliance"}


async def grant_pilot_plan(db: Any, org_id: str) -> None:
    """Record the pilot plan of a company created by a pilot invite as a real subscription row (the caller commits).

    Without the row the company would read as "free" (3 uploads a month). The row has no Stripe ids: it is never billed."""
    import uuid

    from app.models.usage_event import BillingSubscription

    db.add(BillingSubscription(id=str(uuid.uuid4()), org_id=org_id, plan="pilot", status="active"))
    await db.flush()


# ── Usage event recording ──────────────────────────────────────────────────────

async def record_usage_event(
    org_id: str,
    resource: str,       # "upload" | "agent_run" | "connector_sync"
    quantity: int = 1,
    db: Any = None,
    metadata: dict | None = None,
    recorded_at: datetime | None = None,
) -> None:
    """
    Record a billable usage event.
    Fire-and-forget — errors are logged, never raised.
    """
    if db is None:
        return
    try:
        from sqlalchemy import text

        from app.services.privacy.tombstone import refuse_if_erased

        # Try to use usage_events table (may not exist in old migrations)
        async with _guard(db):
            # A raw INSERT is invisible to the session guard (privacy.write_guard): the same lock and tombstone, by
            # hand, inside the savepoint so that any failure of it stays as soft as the INSERT's (an erased
            # company's event is simply not recorded). PostgreSQL only: SQLite has no advisory lock to take, and a
            # read before the INSERT there turns two concurrent writers into "database is locked" (a lost event; the
            # strict xfail race test in tests/test_usage_meter.py would pass for that wrong reason).
            if db.get_bind().dialect.name == "postgresql":
                await refuse_if_erased(db, org_id)
            await db.execute(
                text(
                    "INSERT INTO usage_events (id, org_id, resource, quantity, recorded_at) "
                    "VALUES (:id, :org_id, :resource, :quantity, :recorded_at)"
                ),
                {
                    "id":          __import__("uuid").uuid4().hex,
                    "org_id":      org_id,
                    "resource":    resource,
                    "quantity":    quantity,
                    "recorded_at": recorded_at or datetime.now(UTC),
                },
            )
        await db.commit()
        logger.debug("UsageMeter: recorded %s x%d for org=%s", resource, quantity, org_id)
    except Exception as exc:
        if _table_missing(exc):
            logger.debug("UsageMeter: usage_events not migrated yet, event not recorded")
        else:  # a lost event is an undercount: counted and logged at ERROR, the upload itself stands
            from app.core import degraded

            degraded.report("usage_meter.record", exc)


# ── A duplicate upload does not consume quota ─────────────────────────────────
#
# The gate counts an upload when the file arrives (so a flood is stopped at once; the per-request upload rate limits
# apply on top). Whether the file adds anything is known only when its analysis has been appended to the ledger
# (`ledger.append_job`: new 0, already N). Then the upload is given back: a compensating `upload` event of -1,
# dated the upload's own time (so it nets inside the month it was counted in, not the month it was analysed).
# Two zero-quantity marker rows keyed by the job make it exact and repeatable: `upload_job:<id>` says "this job was
# metered" (jobs of the demo, accountant moves and the like never were, and are never refunded), `upload_back:<id>`
# says "already given back". They are not counted by anything (quantity 0) and are pruned with the other events.

_METERED = "upload_job:"
_RETURNED = "upload_back:"


async def meter_upload(db: Any, org_id: str, job_id: str) -> None:
    """Count one accepted upload and remember which job it was (see above). Never raises (as `record_usage_event`)."""
    await record_usage_event(org_id, "upload", db=db)
    await record_usage_event(org_id, f"{_METERED}{job_id}", quantity=0, db=db)


async def return_upload(db: Any, org_id: str, job_id: str, uploaded_at: datetime | None) -> bool:
    """Give back the quota of an upload whose file added nothing. True when it did. Idempotent; never raises:
    a failed refund leaves the upload counted (the safe side)."""
    if db is None:
        return False
    try:
        from sqlalchemy import text

        from app.services.privacy.tombstone import OrgErasedError, refuse_if_erased

        async with _guard(db):
            found = (await db.execute(
                text("SELECT resource FROM usage_events WHERE org_id = :o AND resource IN (:m, :r)"),
                {"o": org_id, "m": f"{_METERED}{job_id}", "r": f"{_RETURNED}{job_id}"},
            )).scalars().all()
        if f"{_METERED}{job_id}" not in found or f"{_RETURNED}{job_id}" in found:
            return False
        when = uploaded_at or datetime.now(UTC)
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        async with _guard(db):
            # A raw INSERT is invisible to the session guard: the erasure check by hand (PostgreSQL only, as in
            # `record_usage_event`). An erased company's refund is simply not written.
            if db.get_bind().dialect.name == "postgresql":
                await refuse_if_erased(db, org_id)
            for resource, quantity in (("upload", -1), (f"{_RETURNED}{job_id}", 0)):
                await db.execute(
                    text(
                        "INSERT INTO usage_events (id, org_id, resource, quantity, recorded_at) "
                        "VALUES (:id, :org_id, :resource, :quantity, :recorded_at)"
                    ),
                    {"id": __import__("uuid").uuid4().hex, "org_id": org_id, "resource": resource,
                     "quantity": quantity, "recorded_at": when},
                )
        await db.commit()
        return True
    except OrgErasedError:  # the company is gone: nothing to give back, and the post-analysis path goes on
        return False
    except Exception as exc:
        if not _table_missing(exc):
            from app.core import degraded

            degraded.report("usage_meter.return_upload", exc)
        return False


# ── Plan resolution ────────────────────────────────────────────────────────────

async def get_org_subscription(org_id: str, db: Any) -> dict[str, str]:
    """THE answer to "which plan is this company on": `{"plan", "status"}`, read from the subscription row
    (`billing_subscriptions`, the newest `active` one). Every reader (the upload gate, `GET /billing/subscription`,
    `GET /billing/usage`, `GET /org/me`, the sidebar) goes through here; `organizations.plan` and
    `organizations.subscription_plan` are not trusted (they were never written for a pilot invite, so a pilot company
    read "free" on screen while the meter let it upload 100 files).

    No active row, an unknown plan name, or a row in any other status (an operator cancelled the pilot grant, a
    subscription ended): "free". A pilot row has no end date: it stays until an operator changes its status; a row
    with `current_period_end` in the past is not read as ended here, the payment provider's webhook flips `status`.
    A database failure raises `MeteringUnavailable`; it is never read as "free"."""
    if db is None:
        return {"plan": "free", "status": "inactive"}
    try:
        from sqlalchemy import text
        async with _guard(db):
            result = await db.execute(
                text(
                    "SELECT plan, status FROM billing_subscriptions "
                    "WHERE org_id = :org_id AND status IN ('active', 'trialing', 'past_due') "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"org_id": org_id},
            )
        row = result.fetchone()
        if row and row[0] in PLAN_LIMITS:
            return {"plan": row[0], "status": row[1]}
    except Exception as exc:
        if not _table_missing(exc):
            raise _unavailable("plan_lookup", exc) from exc
        logger.debug("UsageMeter: billing_subscriptions not migrated yet: plan is free")
    return {"plan": "free", "status": "inactive"}


async def get_org_plan(org_id: str, db: Any) -> str:
    """The plan name of a company (see `get_org_subscription`)."""
    return (await get_org_subscription(org_id, db))["plan"]


async def set_org_subscription(
    db: Any, org_id: str, plan: str, status: str, *,
    stripe_customer_id: str | None = None, stripe_subscription_id: str | None = None,
) -> None:
    """Write a company's subscription row (insert or update; the caller commits). The one writer besides the pilot
    grant: the payment provider's webhook goes through here, so the resolver sees what the webhook says."""
    import uuid

    from sqlalchemy import select

    from app.models.usage_event import BillingSubscription

    row = (await db.execute(select(BillingSubscription).where(BillingSubscription.org_id == org_id))).scalar_one_or_none()
    if row is None:
        row = BillingSubscription(id=str(uuid.uuid4()), org_id=org_id, plan=plan, status=status)
        db.add(row)
    else:
        row.plan, row.status = plan, status
    if stripe_customer_id is not None:
        row.stripe_customer_id = stripe_customer_id
    if stripe_subscription_id is not None:
        row.stripe_subscription_id = stripe_subscription_id
    await db.flush()


# ── Usage counting ─────────────────────────────────────────────────────────────

async def get_monthly_usage(
    org_id: str,
    resource: str,
    db: Any,
) -> int:
    """Return how many times resource was used this calendar month."""
    if db is None:
        return 0
    # The quota month is the business (Europe/Istanbul) month: its first instant, as an aware-UTC value. Resolved
    # OUTSIDE the try: a mistyped BUSINESS_TIMEZONE is a configuration error and must never read as "0 used"
    # (a company at its limit would upload without bound). Preflight refuses it at start as well.
    month_start = business_month_start_utc()
    try:
        from sqlalchemy import text

        async with _guard(db):
            result = await db.execute(
                text(
                    "SELECT COALESCE(SUM(quantity), 0) FROM usage_events "
                    "WHERE org_id = :org_id "
                    "AND resource = :resource "
                    "AND recorded_at >= :month_start"
                ),
                {
                    "org_id":      org_id,
                    "resource":    resource,
                    "month_start": month_start,
                },
            )
        row = result.fetchone()
        return max(0, int(row[0])) if row else 0
    except Exception as exc:
        if not _table_missing(exc):
            raise _unavailable("count", exc) from exc
        logger.debug("UsageMeter: usage_events not migrated yet: metering is off")
        return 0


# ── Main gate: check + increment ──────────────────────────────────────────────

_RESOURCE_TR = {"upload": "dosya yükleme", "agent_run": "ajan çalıştırma", "connector_sync": "bağlayıcı senkronizasyon"}


_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def next_reset_label() -> str:
    """The day the monthly quota starts again (the first of next business month), e.g. "1 Ocak 2027"."""
    from app.core.clock import business_month_start

    first = business_month_start()
    year, month = (first.year + 1, 1) if first.month == 12 else (first.year, first.month + 1)
    return f"1 {_AYLAR[month - 1]} {year}"


def _ask_us() -> str:
    """What to do about a limit that is reached: the operator's support contact when there is one; otherwise only what
    is true everywhere, where the plan and this month's use are shown (`/billing`). No administrator is named (the
    owner of a company has none above them) and no way to buy more is promised, since there may be none."""
    from app.config import get_settings

    contact = get_settings().support_contact.strip()
    return (
        f"Ek kota için bize yazın: {contact}." if contact
        else "Planınızı ve bu ayki kullanımınızı Faturalama sayfasında görebilirsiniz."
    )


class UsageLimitExceeded(Exception):
    """Raised when an org has exceeded their plan limit for a resource. The message says what the limit is and when
    it resets, and never sends anyone to a checkout (there may be no payment provider: see `/billing`)."""
    def __init__(self, resource: str, plan: str, limit: int, current: int):
        self.resource = resource
        self.plan     = plan
        self.limit    = limit
        self.current  = current
        what = _RESOURCE_TR.get(resource, resource)
        name = str(PLAN_LIMITS.get(plan, {}).get("display_name", plan))
        super().__init__(
            f"Aylık {what} limitiniz doldu ({current}/{limit}, paket: {name}). "
            f"Kota {next_reset_label()} tarihinde yenilenir. {_ask_us()}"
        )


class AgentNotAllowed(Exception):
    """Raised when an org's plan doesn't include access to an agent."""
    def __init__(self, agent: str, plan: str):
        self.agent = agent
        self.plan  = plan
        super().__init__(
            f"'{agent}' ajanına erişim için Pro plan gereklidir. "
            f"Mevcut planınız: {plan}. {_ask_us()}"
        )


async def check_upload_limit(
    org_id: str,
    db: Any,
) -> None:
    """
    Check if org can perform another upload this month.
    Raises UsageLimitExceeded if limit reached.
    Does NOT record the event — call record_usage_event after successful upload.
    """
    plan_name = await get_org_plan(org_id, db)
    limits    = plan_limits(plan_name)
    max_uploads = limits["uploads_per_month"]

    if max_uploads == -1:
        return  # Unlimited

    current = await get_monthly_usage(org_id, "upload", db)
    if current >= max_uploads:
        raise UsageLimitExceeded("upload", plan_name, max_uploads, current)

    logger.debug(
        "UsageMeter: upload check OK — org=%s plan=%s usage=%d/%d",
        org_id, plan_name, current, max_uploads,
    )


async def check_agent_access(
    org_id: str,
    agent: str,
    db: Any,
) -> None:
    """
    Check if org's plan allows access to the given C-Suite agent.
    Raises AgentNotAllowed if the plan doesn't include the agent.
    """
    plan_name = await get_org_plan(org_id, db)
    limits    = plan_limits(plan_name)
    allowed   = limits["allowed_agents"]

    if allowed == "*":
        return  # All agents allowed

    if agent.lower() not in [a.lower() for a in allowed]:
        raise AgentNotAllowed(agent, plan_name)


# ── Usage summary ──────────────────────────────────────────────────────────────

async def get_usage_summary(org_id: str, db: Any) -> dict[str, Any]:
    """
    Return usage summary for the current month.
    Used by GET /billing/usage endpoint.
    """
    plan_name = await get_org_plan(org_id, db)
    limits    = plan_limits(plan_name)

    resources  = ["upload", "agent_run", "connector_sync"]
    usage_data: dict[str, Any] = {}

    for resource in resources:
        current = await get_monthly_usage(org_id, resource, db)
        limit_key = f"{resource}s_per_month"
        max_val   = limits.get(limit_key, -1)
        usage_data[resource] = {
            "used":      current,
            "limit":     max_val,
            "unlimited": max_val == -1,
            "pct":       round(current / max_val * 100, 1) if max_val > 0 else 0,
        }

    return {
        "org_id":       org_id,
        "plan":         plan_name,
        "plan_display": limits["display_name"],
        "period":       business_month(),
        "resets_on":    next_reset_label(),
        "resources":    usage_data,
        "allowed_agents": limits["allowed_agents"],
    }


# ── Nightly cleanup ───────────────────────────────────────────────────────────

async def prune_old_usage_events(db: Any, days: int = 90) -> int:
    """
    Delete usage events older than `days` days.
    Called by nightly scheduler to prevent unbounded table growth.
    Returns number of rows deleted.
    """
    if db is None:
        return 0
    try:
        from datetime import timedelta

        from sqlalchemy import text

        cutoff = datetime.now(UTC) - timedelta(days=days)
        async with _guard(db):
            result = await db.execute(
                text("DELETE FROM usage_events WHERE recorded_at < :cutoff"),
                {"cutoff": cutoff},
            )
        await db.commit()
        deleted = result.rowcount or 0
        if deleted:
            logger.info("UsageMeter: pruned %d old usage events (older than %dd)", deleted, days)
        return deleted
    except Exception as exc:
        if not _table_missing(exc):
            logger.warning("UsageMeter: prune failed (%s)", type(exc).__name__)
        return 0
