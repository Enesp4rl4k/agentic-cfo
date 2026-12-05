"""An organisation with an active paid subscription is not erased until it is cancelled at Stripe (review of #167).

Payments are not live and the Stripe API is never called here (the cancel is a documented follow-up in
`privacy.subscription_guard`); these tests pin the refusal, its places, the operator override and what does not block.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models.decision import DecidedVia, Decision, DecisionKind
from app.models.erasure_record import OrgErasureRequest
from app.models.organization import Organization
from app.models.usage_event import BillingSubscription
from app.services.decisions import record_decision
from app.services.privacy import erasure_flow, subscription_guard
from tests.api_helpers import kullanici
from tests.test_erasure_flow import OP, ORG, _owner_company, _scheduled

PAID = {"subscription_plan": "pro", "subscription_status": "active", "stripe_subscription_id": "sub_test_123"}


@pytest.fixture(autouse=True)
def _no_stripe_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Stripe API is never reached from the erasure: a call fails the test."""
    from app.services import stripe_billing

    def boom(*_a: Any, **_k: Any) -> None:
        raise AssertionError("the erasure called the Stripe API")

    monkeypatch.setattr(stripe_billing.StripeService, "cancel_subscription", boom)
    monkeypatch.setattr(stripe_billing.StripeService, "get_subscription", boom)


async def _set_org(client: Any, org: str, **values: Any) -> None:
    async with client._maker() as db:
        row = await db.get(Organization, org)
        for key, value in values.items():
            setattr(row, key, value)
        await db.commit()


async def _requests(client: Any) -> int:
    async with client._maker() as db:
        return int((await db.execute(select(func.count()).select_from(OrgErasureRequest))).scalar_one())


async def test_the_owner_cannot_even_start_an_erasure_while_a_paid_subscription_is_active(client) -> None:
    hdr, org, _ = await _owner_company(client, "paid@example.com")
    await _set_org(client, org, **PAID)
    r = await client.post(f"{ORG}/request", json={}, headers=hdr)
    assert r.status_code == 409
    detail = r.json()["error"]
    assert "abonelik" in detail and "Faturalama" in detail and "iptal" in detail  # says what to do
    assert await _requests(client) == 0, "a refused request left a row"


@pytest.mark.parametrize("values", [
    {},  # a company that never paid: plan free, status inactive
    {"subscription_plan": "pro", "subscription_status": "cancelled", "stripe_subscription_id": None},
    {"subscription_plan": "free", "subscription_status": "active", "stripe_subscription_id": None},
    {"subscription_plan": "starter", "subscription_status": "inactive", "stripe_subscription_id": "sub_old"},
])
async def test_what_cannot_bill_does_not_block(client, values: dict[str, Any]) -> None:
    hdr, org, _ = await _owner_company(client, f"free{uuid.uuid4().hex[:6]}@example.com")
    await _set_org(client, org, **values)
    r = await client.post(f"{ORG}/request", json={}, headers=hdr)
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("status", ["active", "trialing", "past_due"])
async def test_every_status_stripe_still_bills_blocks(client, status: str) -> None:
    hdr, org, _ = await _owner_company(client, f"st{uuid.uuid4().hex[:6]}@example.com")
    await _set_org(client, org, **{**PAID, "subscription_status": status})
    assert (await client.post(f"{ORG}/request", json={}, headers=hdr)).status_code == 409


async def test_the_billing_subscription_table_blocks_too_and_a_cancelled_or_free_row_does_not(client) -> None:
    hdr, org, _ = await _owner_company(client, "bs@example.com")
    async with client._maker() as db:
        db.add(BillingSubscription(id=str(uuid.uuid4()), org_id=org, plan="pro", status="active",
                                   stripe_subscription_id="sub_b1"))
        await db.commit()
        found = await subscription_guard.active_paid_subscription(db, org)
        assert found is not None and found.source == "billing_subscriptions" and found.plan == "pro"
    assert (await client.post(f"{ORG}/request", json={}, headers=hdr)).status_code == 409
    async with client._maker() as db:
        row = (await db.execute(select(BillingSubscription).where(BillingSubscription.org_id == org))).scalar_one()
        row.status = "cancelled"
        await db.commit()
        assert await subscription_guard.active_paid_subscription(db, org) is None
        row.status, row.plan, row.stripe_subscription_id = "active", "free", None  # the default free record
        await db.commit()
        assert await subscription_guard.active_paid_subscription(db, org) is None
    assert (await client.post(f"{ORG}/request", json={}, headers=hdr)).status_code == 200


async def test_a_subscription_that_begins_after_the_request_blocks_the_confirmation(client) -> None:
    hdr, org, _ = await _owner_company(client, "late@example.com")
    r = await client.post(f"{ORG}/request", json={}, headers=hdr)
    d = r.json()["data"]
    await _set_org(client, org, **PAID)
    c = await client.post(f"{ORG}/{d['request_id']}/confirm", json={"confirmation_phrase": d["confirmation_phrase"]}, headers=hdr)
    assert c.status_code == 409 and "Faturalama" in c.json()["error"]
    async with client._maker() as db:
        assert (await db.get(OrgErasureRequest, d["request_id"])).status == "pending"  # untouched, can be retried


async def test_the_executor_blocks_a_scheduled_erasure_when_a_subscription_began_in_the_cooling_off(client) -> None:
    hdr, org, _ = await _owner_company(client, "cooling@example.com")
    rid, _ = await _scheduled(client, hdr)
    await _set_org(client, org, **PAID)
    async with client._maker() as db:
        req = await db.get(OrgErasureRequest, rid)
        req.execute_after = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()
        counts = await erasure_flow.execute_due(db)
        assert counts["blocked"] == 1 and counts["executed"] == 0
        req = await db.get(OrgErasureRequest, rid)
        assert req.status == erasure_flow.BLOCKED and req.blocked_reason == "active_subscription"
        assert req.target_org_id == org, "the id is kept: nothing was erased"
        assert (await db.get(Organization, org)).name != "[erased]"
        assert (await erasure_flow.execute_due(db))["executed"] == 0  # blocked is final; a new request is the way on


async def test_once_cancelled_in_stripe_a_new_request_goes_through_and_erases(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "erasure_cooling_off_days", 0)
    hdr, org, _ = await _owner_company(client, "after@example.com")
    await _set_org(client, org, **PAID)
    assert (await client.post(f"{ORG}/request", json={}, headers=hdr)).status_code == 409
    await _set_org(client, org, subscription_status="cancelled", stripe_subscription_id=None)  # the webhook's doing
    _, data = await _scheduled(client, hdr)
    assert data["status"] == "executed"


async def test_only_a_platform_operator_can_override_and_the_override_is_on_the_record(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "platform_operator_emails", "ops@example.com")
    owner, org, _ = await _owner_company(client, "company@example.com")
    ops, _, _ = await kullanici(client, "ops@example.com", attach_org=False, role="analyst")
    await _set_org(client, org, **PAID)
    body = {"org_id": org, "verification_ref": "TICKET-77", "confirmation_phrase": "ERASE company"}
    refused = await client.post(OP, json=body, headers=ops)
    assert refused.status_code == 409 and "override_active_subscription" in refused.json()["error"]
    assert "Stripe" in refused.json()["error"] and "docs/ops/runbooks/offboard-and-erasure.md" in refused.json()["error"]
    assert await _requests(client) == 0
    assert (await client.post(OP, json={**body, "override_active_subscription": True}, headers=owner)).status_code == 403
    ok = await client.post(OP, json={**body, "override_active_subscription": True}, headers=ops)
    assert ok.status_code == 200, ok.text
    rid = ok.json()["data"]["request_id"]
    async with client._maker() as db:
        rec = (await db.execute(select(Decision).where(Decision.target_id == rid, Decision.outcome == "scheduled"))).scalar_one()
        assert rec.after["subscription_override"] is True and rec.after["acting_role"] == "platform_operator"
        req = await db.get(OrgErasureRequest, rid)
        req.execute_after = datetime.now(UTC) - timedelta(minutes=1)
        await db.commit()
        assert (await erasure_flow.execute_due(db))["executed"] == 1  # the override reaches the executor
        assert (await db.get(Organization, org)).name == "[erased]"


async def test_an_override_without_the_flag_or_from_anyone_but_an_operator_is_not_honoured(client) -> None:
    _, org, _ = await _owner_company(client, "forged@example.com")
    rid = str(uuid.uuid4())
    async with client._maker() as db:
        # a decision whose `after` carries the key but names the OWNER (what a forged or mistaken record would look like)
        await record_decision(db, org_id=org, kind=DecisionKind.ERASURE, target_type="org_erasure_request", target_id=rid,
                              outcome="scheduled", decided_via=DecidedVia.SYSTEM,
                              after={"acting_role": "owner", subscription_guard.OVERRIDE_KEY: True})
        await record_decision(db, org_id=org, kind=DecisionKind.ERASURE, target_type="org_erasure_request", target_id=rid,
                              outcome="scheduled", decided_via=DecidedVia.SYSTEM,
                              after={"acting_role": "platform_operator"})  # the operator, but no override
        await db.commit()
        assert not await subscription_guard.override_recorded(db, rid, org)
        await record_decision(db, org_id=org, kind=DecisionKind.ERASURE, target_type="org_erasure_request", target_id=rid,
                              outcome="scheduled", decided_via=DecidedVia.SYSTEM,
                              after={"acting_role": "platform_operator", subscription_guard.OVERRIDE_KEY: True})
        await db.commit()
        assert await subscription_guard.override_recorded(db, rid, org)
        assert not await subscription_guard.override_recorded(db, str(uuid.uuid4()), org)  # another request


async def test_the_operator_route_without_a_subscription_is_unchanged(client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "platform_operator_emails", "ops@example.com")
    _, org, _ = await _owner_company(client, "company@example.com")
    ops, _, _ = await kullanici(client, "ops@example.com", attach_org=False, role="analyst")
    ok = await client.post(OP, json={"org_id": org, "verification_ref": "TICKET-1", "confirmation_phrase": "ERASE company"}, headers=ops)
    assert ok.status_code == 200 and ok.json()["data"]["status"] == "scheduled"
    async with client._maker() as db:
        rec = (await db.execute(select(Decision).where(Decision.org_id == org, Decision.outcome == "scheduled"))).scalar_one()
        assert "subscription_override" not in rec.after


def test_the_owners_409_message_names_the_billing_controls_that_exist() -> None:
    """The message once sent the owner to "Faturalama > Aboneliği iptal et", a button the billing page never had: the page only
    has "Aboneliği yönet" (it opens the Stripe portal). The message must carry the labels the frontend really shows, tr and en."""
    import re
    from pathlib import Path

    messages = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "i18n" / "messages"
    labels = {
        lang: re.search(r'^\s*managePortal: "([^"]+)"', (messages / f"{lang}.ts").read_text(encoding="utf-8"), re.MULTILINE)
        for lang in ("tr", "en")
    }
    assert all(labels.values()), "managePortal not found in the i18n files"
    text = subscription_guard.OWNER_MESSAGE
    assert labels["tr"].group(1) in text and labels["en"].group(1) in text
    assert "Aboneliği iptal et" not in text
