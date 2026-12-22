"""Saved alert settings are applied by both senders (the nightly `NotificationService` and the KRI scan).

One gate (`services/alert_policy.py`): minimum severity, quiet hours, channel toggles. A company with no
preference row behaves as before."""
from __future__ import annotations

import ast
import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.agents.orchestration import proactive_alerts
from app.agents.orchestration.proactive_alerts import AlertEvent, ProactiveAlertOrchestrator
from app.api.ops import _outbox
from app.core import clock
from app.models.alert_preference import AlertPreference
from app.models.in_app_notification import InAppNotification
from app.models.outbox_message import OutboxMessage
from app.services import alert_policy, notification_service, outbox
from app.services.alert_router import AlertAction, AlertDecision, RawAlert
from app.services.notification_service import NotificationService
from tests.db_helpers import gecici_oturum

SLACK = "https://hooks.slack.test/services/T000/B000/secret"
NIGHT = datetime(2026, 11, 25, 23, 30, tzinfo=UTC)
MORNING = datetime(2026, 11, 26, 7, 0, tzinfo=UTC)


@pytest_asyncio.fixture
async def db():
    import app.models  # noqa: F401

    async with gecici_oturum() as session:
        yield session


async def _prefs(db, **fields) -> None:
    values = {
        "channels": '["dashboard", "slack", "email", "whatsapp"]', "slack_webhook_url": SLACK,
        "email_recipients": json.dumps(["a@x.com"]), "whatsapp_number": "+905551234567", **fields,
    }
    db.add(AlertPreference(org_id="org-1", **values))
    await db.commit()


async def _nightly(db, *levels: str, **kwargs) -> dict[str, int]:
    decisions = [
        AlertDecision(action=AlertAction.ESCALATE, priority_score=1.0, alert=RawAlert(
            level=level, message=f"{level} uyarısı", domain="cfo", source="cashflow", job_id="j"))
        for level in levels
    ]
    return await NotificationService().deliver(decisions, "org-1", "Acme", db, **kwargs)


async def _kri(db, severity: str) -> AlertEvent:
    orch = ProactiveAlertOrchestrator(db=db)
    alert = AlertEvent(
        alert_id=f"al-{severity}", org_id="org-1", trigger="kri_breach", severity=severity,
        title="Kasa", body="Nakit", metadata={"kri": {"name": "k"}},
        channels=await orch._get_alert_channels("org-1", severity), created_at=clock.now().timestamp(),
    )
    await orch._dispatch_alert(alert)
    assert alert.dispatch_errors == []
    return alert


async def _rows(db) -> list[OutboxMessage]:
    return list((await db.execute(select(OutboxMessage))).scalars())


async def _bell(db) -> list[str]:
    return sorted((await db.execute(select(InAppNotification.level))).scalars())


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


# ── minimum severity ──────────────────────────────────────────────────────────

async def test_nightly_sends_nothing_below_the_minimum_severity_in_app_included(db):
    await _prefs(db, min_severity="critical")
    result = await _nightly(db, "warning", "error", "info")
    assert set(result.values()) == {0}
    assert await _rows(db) == [] and await _bell(db) == []


async def test_nightly_keeps_only_the_levels_at_or_above_the_minimum(db):
    await _prefs(db, min_severity="warning")
    await _nightly(db, "info", "warning")
    assert await _bell(db) == ["warning"]
    assert all("info uyarısı" not in r.body for r in await _rows(db))


async def test_kri_scan_sends_nothing_below_the_minimum_severity(db):
    await _prefs(db, min_severity="critical")
    assert (await _kri(db, "high")).channels == []
    assert await _rows(db) == [] and await _bell(db) == []
    await _kri(db, "critical")
    assert sorted(r.channel for r in await _rows(db)) == ["email", "slack"]


# ── quiet hours ───────────────────────────────────────────────────────────────

async def test_nightly_defers_non_critical_messages_until_quiet_hours_end(db):
    await _prefs(db, quiet_hours_start=23, quiet_hours_end=7)
    with clock.pinned(NIGHT, tick=False):
        await _nightly(db, "warning")
        await db.commit()
        rows = await _rows(db)
        assert sorted(r.channel for r in rows) == ["email", "slack", "whatsapp"]
        assert {_utc(r.next_attempt_at) for r in rows} == {MORNING}
        assert await _bell(db) == ["warning"]  # in-app is not delayed
        assert await outbox.deliver_pending(db) == {"sent": 0, "failed": 0, "retry": 0}
    with clock.pinned(MORNING, tick=False):
        assert (await outbox.deliver_pending(db))["sent"] == 3


async def test_kri_scan_defers_non_critical_and_sends_critical_at_once(db):
    await _prefs(db, quiet_hours_start=23, quiet_hours_end=7)
    with clock.pinned(NIGHT, tick=False):
        await _kri(db, "high")
        await _kri(db, "critical")
    due = {r.key: _utc(r.next_attempt_at) for r in await _rows(db)}
    assert len(due) == 4
    assert all(at == (None if "al-critical" in key else MORNING) for key, at in due.items())


async def test_nightly_sends_critical_now_and_the_rest_after_quiet_hours(db):
    await _prefs(db, channels='["email"]', quiet_hours_start=23, quiet_hours_end=7)
    with clock.pinned(NIGHT, tick=False):
        result = await _nightly(db, "critical", "warning")
    rows = await _rows(db)
    assert result["email"] == 2 and result["dashboard"] == 2
    assert sorted(("warning uyarısı" in r.body, r.next_attempt_at is None) for r in rows) == [
        (False, True), (True, False)]


@pytest.mark.parametrize(("start", "end", "hour", "until"), [
    (23, 7, 23, datetime(2026, 11, 26, 7, tzinfo=UTC)), (23, 7, 6, datetime(2026, 11, 25, 7, tzinfo=UTC)),
    (23, 7, 7, None), (23, 7, 22, None), (1, 5, 3, datetime(2026, 11, 25, 5, tzinfo=UTC)), (1, 5, 5, None),
    (7, 7, 7, None), (None, 7, 3, None), (23, 30, 23, None),
])
def test_quiet_window_edges(start, end, hour, until):
    pref = AlertPreference(min_severity="info", channels="[]", quiet_hours_start=start, quiet_hours_end=end)
    with clock.pinned(datetime(2026, 11, 25, hour, 15, tzinfo=UTC), tick=False):
        assert alert_policy.gate(pref, "warning").not_before == until


async def test_a_message_waiting_for_quiet_hours_is_not_a_stuck_outbox(db):
    await _prefs(db, channels='["email"]', quiet_hours_start=23, quiet_hours_end=7)
    with clock.pinned(NIGHT, tick=False):
        await _nightly(db, "warning")
    with clock.pinned(datetime(2026, 11, 26, 6, 0, tzinfo=UTC), tick=False):
        assert (await _outbox(db))["pending_overdue"] == 0
    with clock.pinned(datetime(2026, 11, 26, 7, 30, tzinfo=UTC), tick=False):
        assert (await _outbox(db))["pending_overdue"] == 1


async def test_a_connection_test_is_neither_filtered_nor_delayed(db):
    await _prefs(db, min_severity="critical", quiet_hours_start=23, quiet_hours_end=7)
    with clock.pinned(NIGHT, tick=False):
        result = await _nightly(db, "info", connection_test=True)
    assert result["slack"] == 1 and all(r.next_attempt_at is None for r in await _rows(db))


# ── channel toggles ───────────────────────────────────────────────────────────

@pytest.mark.parametrize(("channels", "expected"), [
    ('["dashboard"]', []), ('["dashboard", "email"]', ["email"]), ('["slack"]', ["slack"]),
])
async def test_kri_scan_honours_the_channel_toggles(db, channels, expected):
    await _prefs(db, channels=channels)
    await _kri(db, "critical")
    assert sorted(r.channel for r in await _rows(db)) == expected
    assert await _bell(db) == ["critical"]


# ── no preference row: as before ──────────────────────────────────────────────

async def test_without_a_preference_row_both_senders_stay_in_app_only(db):
    with clock.pinned(NIGHT, tick=False):
        result = await _nightly(db, "info", "critical")
        assert (await _kri(db, "medium")).channels == ["in_app"]
    assert result["dashboard"] == 2 and await _rows(db) == []
    assert await _bell(db) == ["critical", "info", "info"]


# ── neither sender goes round the gate ────────────────────────────────────────

async def test_both_senders_ask_the_shared_gate(db, monkeypatch):
    await _prefs(db)
    monkeypatch.setattr(alert_policy, "gate", lambda *a, **k: None)
    await _nightly(db, "critical")
    await _kri(db, "critical")
    assert await _rows(db) == [] and await _bell(db) == []


@pytest.mark.parametrize("module", [notification_service, proactive_alerts])
def test_every_message_a_sender_queues_carries_the_gates_not_before(module):
    calls = [
        node for node in ast.walk(ast.parse(Path(inspect.getfile(module)).read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr.startswith("enqueue") and ast.unparse(node.func.value) == "outbox"
    ]
    assert calls
    assert all("not_before" in {k.arg for k in call.keywords} for call in calls)
