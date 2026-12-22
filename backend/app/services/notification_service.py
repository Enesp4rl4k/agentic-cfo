"""
Notification Service — Deliver alerts via Slack, email, and in-app channels.

Usage:
    service = NotificationService()
    await service.deliver(decisions, org_id=org_id, db=db)

Channels:
  - slack, email, whatsapp → one outbox row each (ADR 0003). This module sends nothing:
    the outbox delivers, retries and records, and checks the recipient against the
    organisation's configured ones. The channel list is the organisation's standing preference.
  - dashboard → Persists InAppNotification rows for frontend polling

A channel that cannot be queued does not block the others.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core import degraded
from app.core.branding import get_brand
from app.services import alert_policy
from app.services.alert_router import AlertDecision

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _alert_emoji(level: str) -> str:
    return {"critical": "🔴", "warning": "🟡", "info": "🔵"}.get(level, "⚪")


def _build_email_body(decisions: list[AlertDecision], org_name: str = "") -> tuple[str, str]:
    """Returns (subject, plain-text body): Turkish, with the product name, the signature and the reason."""
    from app.core.clock import business_today
    from app.core.turkish import long_date
    from app.services import mail_text

    actionable = [d for d in decisions if d.is_actionable]
    critical = [d for d in actionable if d.alert.level == "critical"]
    brand = mail_text.brand_name()
    who = f" — {mail_text.one_line(org_name, 80)}" if org_name else ""
    subject = (
        f"{brand}: {len(critical)} kritik uyarı{who}"
        if critical
        else f"{brand}: {len(actionable)} uyarı özeti{who}"
    )

    paragraphs = [f"Uyarı özeti — {long_date(business_today())}"]
    for d in actionable[:15]:
        paragraphs.append(
            f"{_alert_emoji(d.alert.level)} [{d.alert.domain.upper()}] {d.alert.level.upper()}\n"
            f"{d.alert.message}\n"
            f"Kaynak: {d.alert.source}"
        )
    paragraphs.append("Bildirim tercihlerinizi Ayarlar > Bildirimler bölümünden yönetebilirsiniz.")
    why = f"Bu e-postayı, şirketinizin {brand} uyarı bildirimlerinin alıcıları arasında olduğunuz için aldınız."
    return subject, mail_text.finish(mail_text.TR, paragraphs, why)


# ── Main service ──────────────────────────────────────────────────────────────

class NotificationService:
    """
    Delivers alert decisions to configured channels.

    Channels resolved in priority order:
      1. Per-org AlertPreference (DB) — if available
      2. Global config fallback (Settings)
    """

    async def deliver(
        self,
        decisions: list[AlertDecision],
        org_id: str,
        org_name: str = "",
        db: Any = None,
        commit: bool = True,
        connection_test: bool = False,
    ) -> dict[str, int]:
        """
        Deliver actionable alert decisions to all configured channels.
        Returns a dict of {channel: count_delivered}.

        What the company's settings filter or delay: `services/alert_policy.py` (`connection_test`
        skips the minimum severity and quiet hours).

        `commit=False` leaves the transaction to the caller: the scheduler's ledger run commits the
        queued rows (outbox, in-app) and its `done` mark together (`services/schedule_runner.py`).
        """
        actionable = [d for d in decisions if d.is_actionable]
        if not actionable:
            return {}

        results: dict[str, int] = {"slack": 0, "email": 0, "whatsapp": 0, "dashboard": 0}  # rows queued

        # Load per-org preferences (if DB available)
        prefs = await self._load_preferences(org_id, db)
        if prefs.get("preferences_unavailable"):
            results["preferences_unavailable"] = 1  # the chosen channels could not be read: dashboard only

        # The company's settings decide what is notified, where and when (the same gate as the KRI scan).
        allowed: list[AlertDecision] = []
        for verdict, batch in alert_policy.batches(prefs.get("row"), actionable, connection_test=connection_test):
            allowed += batch
            later = verdict.not_before

            # Slack delivery
            if "slack" in verdict.channels:
                webhook_url = prefs.get("slack_webhook") or await self._global_slack_url()
                if webhook_url:
                    results["slack"] += await self._queue_slack(batch, webhook_url, org_id, org_name, db, later)

            # Email delivery
            if "email" in verdict.channels:
                recipients = prefs.get("email_recipients", [])
                if recipients:
                    results["email"] += await self._queue_email(batch, recipients, org_id, org_name, db, later)

            # WhatsApp (queued; the outbox sends via Meta Cloud API or Twilio)
            if "whatsapp" in verdict.channels:
                whatsapp_number = prefs.get("whatsapp_number")
                if whatsapp_number:
                    results["whatsapp"] += await self._queue_whatsapp(
                        batch, whatsapp_number, org_id, org_name, db, later
                    )

        # In-app (always deliver dashboard notifications)
        if db is not None and allowed:
            saved = await self._save_in_app(allowed, org_id, db, commit=commit)
            results["dashboard"] = saved

        logger.info(
            "NotificationService: org=%s delivered slack=%d email=%d whatsapp=%d dashboard=%d",
            org_id, results["slack"], results["email"], results["whatsapp"], results["dashboard"],
        )
        return results

    # ── Slack ─────────────────────────────────────────────────────────────────

    async def _queue_slack(
        self,
        decisions: list[AlertDecision],
        webhook_url: str,
        org_id: str,
        org_name: str,
        db: Any,
        not_before: datetime | None = None,
    ) -> int:
        """Write the Slack message to the outbox (ADR 0003); delivery and its outcome are
        the outbox's. Returns 1 when a row was queued, 0 when nothing could be queued."""
        if db is None:
            logger.warning("Slack alert not queued: no database session for the outbox")
            return 0
        actionable = [d for d in decisions if d.is_actionable]
        if not actionable:
            return 0
        from app.services import outbox

        lines = [
            f"{_alert_emoji(d.alert.level)} [{d.alert.domain.upper()}] "
            f"{d.alert.level.upper()}: {d.alert.message[:200]}"
            for d in actionable[:8]
        ]
        severity = "critical" if any(d.alert.level == "critical" for d in actionable) else "warning"
        text = "\n".join(lines)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        day = datetime.now(UTC).strftime("%Y%m%d")
        await outbox.enqueue_slack(
            db,
            key=f"notification:{org_id}:{day}:{digest}:slack",
            org_id=org_id,
            webhook_url=webhook_url,
            title=f"C-Suite Alert{'  |  ' + org_name if org_name else ''}",
            message=text,
            severity=severity,
            source="notification",
            source_ref=digest,
            not_before=not_before,
        )
        return 1

    # ── Email ─────────────────────────────────────────────────────────────────

    async def _queue_email(
        self,
        decisions: list[AlertDecision],
        recipients: list[str],
        org_id: str,
        org_name: str,
        db: Any,
        not_before: datetime | None = None,
    ) -> int:
        """Write one outbox row per configured recipient (ADR 0003); delivery, retry and the
        recipient check are the outbox's. Returns the number of rows queued."""
        if db is None:
            logger.warning("Alert e-mail not queued: no database session for the outbox")
            return 0
        from app.core.email_address import normalize_email
        from app.services import outbox

        subject, body = _build_email_body(decisions, org_name)
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        day = datetime.now(UTC).strftime("%Y%m%d")
        queued = 0
        for address in sorted({normalize_email(r) for r in recipients if r and r.strip()}):
            await outbox.enqueue(
                db,
                key=f"notification:{org_id}:{day}:{digest}:email:{address}",
                org_id=org_id,
                channel="email",
                recipient=address,
                subject=subject,
                body=body,
                source="notification",
                source_ref=digest,
                not_before=not_before,
            )
            queued += 1
        return queued

    # ── WhatsApp ──────────────────────────────────────────────────────────────

    async def _queue_whatsapp(
        self,
        decisions: list[AlertDecision],
        phone_number: str,
        org_id: str,
        org_name: str,
        db: Any,
        not_before: datetime | None = None,
    ) -> int:
        """Write the WhatsApp text for the organisation's configured number to the outbox.

        Returns 1 when a row was queued. WhatsApp has a 4096-character limit, so the text is
        compact: at most 5 alerts. Sending (Meta Cloud API or Twilio) is the outbox's."""
        actionable = [d for d in decisions if d.is_actionable]
        if db is None or not actionable:
            return 0
        from app.services import outbox

        org_label = f"[{org_name}] " if org_name else ""
        brand = get_brand()
        lines = [f"🔔 {brand.name} Alert {org_label}"]
        for d in actionable[:5]:
            lines.append(f"{_alert_emoji(d.alert.level)} {d.alert.domain.upper()}: {d.alert.message[:120]}")
        if len(actionable) > 5:
            lines.append(f"... ve {len(actionable) - 5} uyarı daha. Dashboard'da görüntüleyin.")
        if brand.app_url:
            lines.append(f"📊 Dashboard: {brand.app_url}")
        text = "\n".join(lines)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        day = datetime.now(UTC).strftime("%Y%m%d")
        await outbox.enqueue_whatsapp(
            db,
            key=f"notification:{org_id}:{day}:{digest}:whatsapp",
            org_id=org_id,
            number=phone_number,
            subject=f"{brand.name} Alert",
            body=text,
            source="notification",
            source_ref=digest,
            not_before=not_before,
        )
        return 1

    # ── In-app ────────────────────────────────────────────────────────────────

    async def _save_in_app(
        self,
        decisions: list[AlertDecision],
        org_id: str,
        db: Any,
        commit: bool = True,
    ) -> int:
        """Save actionable alerts as InAppNotification rows."""
        try:
            from app.models.in_app_notification import InAppNotification
            count = 0
            for d in decisions:
                notif = InAppNotification(
                    org_id=org_id,
                    level=d.alert.level,
                    domain=d.alert.domain,
                    message=d.alert.message,
                    source=d.alert.source,
                    job_id=d.alert.job_id,
                    action=d.action.value,
                    priority_score=d.priority_score,
                )
                db.add(notif)
                count += 1
            if commit:
                await db.commit()
            else:
                await db.flush()
            return count
        except Exception as exc:
            # Used to return 0 ("nothing to save"): an alert that was never stored. It now reaches the caller (the
            # scheduler's ledger run marks the job failed instead of done).
            degraded.soft_fail("notification.save_in_app", exc)
            raise

    # ── Preferences ───────────────────────────────────────────────────────────

    async def _load_preferences(self, org_id: str, db: Any) -> dict[str, Any]:
        """Load org-level notification preferences from DB."""
        if db is None:
            return {"channels": ["dashboard"]}
        try:
            from sqlalchemy import select

            from app.models.alert_preference import AlertPreference
            result = await db.execute(
                select(AlertPreference).where(AlertPreference.org_id == org_id)
            )
            pref = result.scalar_one_or_none()
            if not pref:
                return {"channels": ["dashboard"]}
            channels = json.loads(pref.channels) if pref.channels else ["dashboard"]
            recipients = json.loads(pref.email_recipients) if pref.email_recipients else []
            return {
                "row": pref,
                "channels": channels,
                "slack_webhook": pref.slack_webhook_url,
                "email_recipients": recipients,
                "whatsapp_number": pref.whatsapp_number,
            }
        except Exception as exc:
            # Falling back to "dashboard only" silently dropped the e-mail / Slack / WhatsApp channels the company
            # chose. The fallback stays (an alert should still reach the dashboard) but says so.
            degraded.soft_fail("notification.load_preferences", exc)
            return {"channels": ["dashboard"], "preferences_unavailable": True}

    async def _global_slack_url(self) -> str | None:
        """Return global Slack webhook from settings (fallback)."""
        try:
            from app.config import get_settings
            url = get_settings().slack_webhook_url
            return url if url else None
        except Exception:
            return None
