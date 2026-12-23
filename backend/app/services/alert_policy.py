"""What a company's alert settings let through: the ONE gate both alert senders ask.

Callers: `NotificationService.deliver` (nightly run and other alerts) and the hourly KRI scan
(`ProactiveAlertOrchestrator`). A rule added here holds for both.

Rules:
- no preference row: nothing is filtered or delayed, outbound goes nowhere (in-app only), as before;
- below the minimum severity: no notification at all, in-app included ("Bu düzeyin altındaki uyarılar
  bildirim göndermez.");
- quiet hours (UTC, `AlertPreference`: "suppress non-critical alerts during these hours"): a
  non-critical outbound message is written with a not-before time, the outbox sends it when the window
  ends. Critical alerts and in-app notifications are not delayed;
- `outbound_enabled` off ("Giden uyarıları etkinleştir"): nothing goes out over any channel, critical
  included (the person switched it off); in-app notifications stay.

`daily_digest_enabled` ("Günlük özet") is not read here: it does not say "send nothing".
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.core import clock, degraded

# The levels an in-app notification carries. An unknown level is never hidden by the minimum.
_RANK = {"info": 0, "warning": 1, "error": 1, "critical": 2}


@dataclass(frozen=True)
class Gate:
    """A notification is allowed: over these channels, outbound ones not before `not_before`."""

    channels: frozenset[str]
    not_before: datetime | None = None


def level_of_severity(severity: str) -> str:
    """The KRI scan's severity as the level its in-app notification shows."""
    return {"critical": "critical", "high": "warning", "medium": "warning"}.get(severity, "info")


def _channels(pref: Any) -> frozenset[str]:
    if pref is None or not pref.channels:
        return frozenset({"dashboard"})
    try:
        chosen = json.loads(pref.channels)
        return frozenset(str(c) for c in chosen)
    except (ValueError, TypeError) as exc:
        degraded.soft_fail("alert_policy.channels", exc)
        return frozenset({"dashboard"})


def _quiet_end(pref: Any, now: datetime) -> datetime | None:
    """When the quiet window `now` falls in ends, or None outside one (or with no usable window)."""
    start, end = pref.quiet_hours_start, pref.quiet_hours_end
    if start is None or end is None or start == end or not (0 <= start <= 23 and 0 <= end <= 23):
        return None
    inside = start <= now.hour < end if start < end else (now.hour >= start or now.hour < end)
    if not inside:
        return None
    until = now.replace(hour=end, minute=0, second=0, microsecond=0)
    return until if until > now else until + timedelta(days=1)


def gate(pref: Any, level: str, *, connection_test: bool = False) -> Gate | None:
    """None: no notification for this level. `connection_test` is a person trying a channel: the
    minimum severity, quiet hours and the outbound switch do not apply to it."""
    if pref is None or connection_test:
        return Gate(_channels(pref))
    level = level.lower()
    if _RANK.get(level, _RANK["critical"]) < _RANK.get(pref.min_severity, 0):
        return None
    if pref.outbound_enabled is False:
        return Gate(frozenset())
    return Gate(_channels(pref), None if level == "critical" else _quiet_end(pref, clock.now()))


def batches(pref: Any, decisions: Iterable[Any], *, connection_test: bool = False) -> list[tuple[Gate, list[Any]]]:
    """The decisions that may be notified, grouped by how they may be sent (critical now, the rest
    after quiet hours)."""
    grouped: dict[tuple[frozenset[str], bool], tuple[Gate, list[Any]]] = {}
    for decision in decisions:
        verdict = gate(pref, decision.alert.level, connection_test=connection_test)
        if verdict is not None:
            key = (verdict.channels, verdict.not_before is None)
            grouped.setdefault(key, (verdict, []))[1].append(decision)
    return list(grouped.values())


def kri_channels(pref: Any, severity: str) -> list[str]:
    """Where one KRI-scan alert goes: the chosen channels that also have a target. Slack carries
    critical and high, e-mail also medium; the scan has no WhatsApp."""
    verdict = gate(pref, level_of_severity(severity))
    if verdict is None:
        return []
    channels = ["in_app"]
    if pref is None:
        return channels
    if "slack" in verdict.channels and pref.slack_webhook_url and severity in ("critical", "high"):
        channels.append("slack")
    if "email" in verdict.channels and pref.email_recipients and severity in ("critical", "high", "medium"):
        channels.append("email")
    return channels


def kri_not_before(pref: Any, severity: str) -> datetime | None:
    verdict = gate(pref, level_of_severity(severity))
    return verdict.not_before if verdict else None
