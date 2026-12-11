"""Failed sign-in record, temporary account lockout and alerts for `/auth/login`.

What it does
* Every failed sign-in writes a `login_attempts` row: SHA-256 of the lower-cased typed address, the client IP and
  the time. The attempted password is never seen here, and the typed address is never stored (only its hash).
  The address is counted the same whether or not an account exists, so nothing here (or in the answer) tells a
  stranger which addresses are real. A successful sign-in that ends a run of failures writes a reset marker.
* Lock: when one address has `login_lock_threshold` failures since its last success inside
  `login_failure_window_minutes` (defaults 10 / 15 min), further attempts get the SAME generic 401 as a wrong
  password plus `Retry-After`, until `login_lock_minutes` (15) after the last counted failure. The refused
  attempts are not recorded, so they do not extend the lock: it ends on its own. A correct password resets the
  counter. Per-IP failures are recorded (and counted for the operator alert) but there is no per-IP lock: the
  `/auth/login` limit of 5 requests a minute per IP (middleware/rate_limit.py) already is the per-IP brake.
* Alerts: (a) the account holder gets ONE e-mail when the lock starts (the failure that reaches the threshold; the
  outbox key carries that row's id, refused attempts write nothing, so one lock means one mail); (b) when failures
  system-wide reach `login_failure_alert_threshold` (50) inside the window, every operator gets an
  `operator_alert`, at most once per window (outbox key = window bucket).

Trade-off, stated plainly: a lock by address is a lever for a stranger. Ten failures take about two minutes from
one IP at the 5/min limit, and the lock then lasts 15 minutes, so someone who keeps at it can hold one victim's
sign-in shut at the price of roughly one request a minute: cheaper than the rate limit itself would ever let
through for guessing, and the lock does not need the account to exist. Accepted because the alternative is
unlimited guessing across IPs on one account; softened by: the lock never extends itself (refused attempts are not
counted), it expires on its own, the owner is told by mail, password reset (own limits, mail link) still works,
and operators are alerted to a flood. `LOGIN_GUARD_ENABLED=false` turns the whole thing off.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import clock
from app.core.email_address import normalize_email
from app.models.login_attempt import LoginAttempt

logger = logging.getLogger(__name__)

_KEEP = timedelta(days=1)


@dataclass(frozen=True)
class Verdict:
    locked: bool
    retry_after: int = 0


def email_hash(email: str) -> str:
    return hashlib.sha256(normalize_email(email).encode()).hexdigest()


def _window_start(now: datetime) -> datetime:
    return now - timedelta(minutes=get_settings().login_failure_window_minutes)


async def _since_reset(db: AsyncSession, ehash: str, now: datetime) -> datetime:
    """The start of the counted run: the window start, or the last success inside it if later."""
    start = _window_start(now)
    last_ok = (await db.execute(
        select(func.max(LoginAttempt.created_at)).where(
            LoginAttempt.email_hash == ehash, LoginAttempt.succeeded.is_(True), LoginAttempt.created_at > start)
    )).scalar_one_or_none()
    return max(start, _aware(last_ok)) if last_ok else start


async def _run(db: AsyncSession, ehash: str, now: datetime) -> tuple[int, datetime | None]:
    """(failures in the current run, time of the newest one)."""
    since = await _since_reset(db, ehash, now)
    row = (await db.execute(
        select(func.count(), func.max(LoginAttempt.created_at)).where(
            LoginAttempt.email_hash == ehash, LoginAttempt.succeeded.is_(False), LoginAttempt.created_at > since)
    )).one()
    return int(row[0]), row[1]


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=clock.now().tzinfo)


async def check(db: AsyncSession, email: str) -> Verdict:
    """Whether sign-ins for this address are paused right now (a read only)."""
    settings = get_settings()
    if not settings.login_guard_enabled:
        return Verdict(False)
    now = clock.now()
    count, newest = await _run(db, email_hash(email), now)
    if count < settings.login_lock_threshold or newest is None:
        return Verdict(False)
    until = _aware(newest) + timedelta(minutes=settings.login_lock_minutes)
    if until <= now:
        return Verdict(False)
    return Verdict(True, max(1, int((until - now).total_seconds())))


async def refusal_headers(
    db: AsyncSession, verdict: Verdict, email: str, ip: str | None, user: object | None
) -> dict[str, str]:
    """Headers of the one generic 401: a locked address adds `Retry-After` (the attempt is not counted); any other
    refusal is counted as a failure first."""
    headers = {"WWW-Authenticate": "Bearer"}
    if verdict.locked:
        headers["Retry-After"] = str(verdict.retry_after)
    else:
        await record_failure(db, email, ip, user=user)
    return headers


async def record_failure(db: AsyncSession, email: str, ip: str | None, *, user: object | None = None) -> None:
    """Count one failed sign-in; start the lock and raise the alerts when a threshold is reached. Commits."""
    settings = get_settings()
    if not settings.login_guard_enabled:
        return
    now = clock.now()
    ehash = email_hash(email)
    row = LoginAttempt(email_hash=ehash, ip_address=(ip or None) and ip[:45], succeeded=False, created_at=now)
    db.add(row)
    await db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < now - _KEEP))
    await db.flush()
    count, _ = await _run(db, ehash, now)
    if user is not None and count == settings.login_lock_threshold:
        from app.services import outbox_immediate

        await outbox_immediate.enqueue_login_locked(
            db, key_ref=row.id, org_id=getattr(user, "org_id", None), email=getattr(user, "email", email),
            lock_minutes=settings.login_lock_minutes,
        )
    await _alert_operators(db, now)
    await db.commit()
    from app.services import outbox

    outbox.kick()


async def record_success(db: AsyncSession, email: str, ip: str | None) -> None:
    """A correct password: end the run of failures (a marker row only when there was a run)."""
    settings = get_settings()
    if not settings.login_guard_enabled:
        return
    now = clock.now()
    ehash = email_hash(email)
    count, _ = await _run(db, ehash, now)
    if count:
        db.add(LoginAttempt(email_hash=ehash, ip_address=(ip or None) and ip[:45], succeeded=True, created_at=now))
        await db.commit()


async def _alert_operators(db: AsyncSession, now: datetime) -> None:
    settings = get_settings()
    total = (await db.execute(
        select(func.count()).where(LoginAttempt.succeeded.is_(False), LoginAttempt.created_at > _window_start(now))
    )).scalar_one()
    if total < settings.login_failure_alert_threshold:
        return
    from app.services import mail_capability, outbox_immediate
    from app.services.operator_alerts import operators

    recipients = operators()
    if not recipients or mail_capability.delivery() == "not_configured":
        logger.warning("%d failed sign-ins inside the window; no operator mail can be sent", total)
        return
    window = settings.login_failure_window_minutes
    bucket = int(now.timestamp() // (window * 60))
    for address in recipients:
        await outbox_immediate.enqueue_operator_alert(
            db, key=f"login_failures:{bucket}:{hashlib.sha256(address.encode()).hexdigest()[:12]}", email=address,
            subject="Çok sayıda başarısız giriş denemesi",
            body=(f"Son {window} dakikada sistem genelinde {total} başarısız giriş denemesi kaydedildi "
                  "(eşik aşıldı). Bir parola deneme saldırısı olabilir; günlükte /auth/login isteklerine "
                  "ve kaynak IP'lere bakın.\n"
                  f"{total} failed sign-in attempts across the system in the last {window} minutes."),
        )
