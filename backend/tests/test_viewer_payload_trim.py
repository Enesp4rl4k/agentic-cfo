"""What a viewer receives on the two allowlisted routes that used to say more than the screens use.

`GET /org/me` carried the plan, tax number and head count; `GET /briefing/monday/deliveries` the recipients' e-mail
addresses. A viewer (an invited accountant) reads the company's name and currency, and whether the briefing e-mail
is held, sending or sent: the rest is null in the viewer's answer, the same answer for every other role as before.
"""
from __future__ import annotations

import pytest
import pytest_asyncio

from app.api.org import VIEWER_HIDDEN_ORG_FIELDS
from app.models.organization import Organization
from app.models.outbox_message import OutboxMessage
from app.services.briefing_delivery import SOURCE
from tests.api_helpers import bellek_istemcisi
from tests.test_route_authorisation import _company

P = "/api/v1"
ROLES = ("owner", "admin", "cfo", "smmm", "analyst", "viewer")


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest.mark.asyncio
async def test_org_me_a_viewer_gets_the_screens_fields_and_the_others_are_null(client) -> None:
    org_id, heads = await _company(client, "acme", roles=ROLES)
    async with client._maker() as db:
        org = await db.get(Organization, org_id)
        org.vkn, org.legal_title, org.description = "1234567890", "Acme Anonim Sirketi", "Ambalaj"
        await db.commit()

    owner = (await client.get(f"{P}/org/me", headers=heads["owner"])).json()["data"]
    assert owner["vkn"] == "1234567890" and owner["legal_title"] == "Acme Anonim Sirketi"
    assert owner["member_count"] == len(ROLES) and owner["plan"] and owner["description"] == "Ambalaj"

    viewer = (await client.get(f"{P}/org/me", headers=heads["viewer"])).json()["data"]
    # What a viewer's screens read: still there, and equal to what the owner sees.
    for key in ("org_id", "name", "locale", "country_code", "base_currency", "base_currency_confirmed",
                "effective_currency", "base_state", "regional_packs", "focus_mode", "size_profile"):
        assert viewer[key] == owner[key], key
    assert viewer["name"] == "acme"
    # What it does not read: null, never dropped (the shape does not depend on the role).
    assert set(viewer) == set(owner)
    assert all(viewer[k] is None for k in VIEWER_HIDDEN_ORG_FIELDS)
    text = str(viewer)
    assert "1234567890" not in text and "Acme Anonim" not in text


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [r for r in ROLES if r != "viewer"])
async def test_org_me_is_unchanged_for_every_other_role(client, role) -> None:
    org_id, heads = await _company(client, "acme", roles=ROLES)
    async with client._maker() as db:
        (await db.get(Organization, org_id)).vkn = "1234567890"
        await db.commit()
    body = (await client.get(f"{P}/org/me", headers=heads[role])).json()["data"]
    assert body["vkn"] == "1234567890"
    assert body["member_count"] == len(ROLES)
    assert body["plan"] and body["max_members"] is not None and body["slug"] == "acme"


async def _delivery(client, org_id: str, briefing_id: str) -> None:
    async with client._maker() as db:
        db.add(OutboxMessage(
            key=f"{SOURCE}:{briefing_id}:x", org_id=org_id, channel="email", recipient="muhasebeci@example.com",
            subject="Bulten", body="metin", source=SOURCE, source_ref=briefing_id, status="failed", attempts=3,
            last_error="550 muhasebeci@example.com mailbox unavailable",
        ))
        await db.commit()


@pytest.mark.asyncio
async def test_deliveries_a_viewer_sees_the_status_not_the_addresses(client) -> None:
    org_id, heads = await _company(client, "acme", roles=ROLES)
    await _delivery(client, org_id, "brief-1")
    url = f"{P}/briefing/monday/deliveries"

    owner = (await client.get(url, params={"briefing_id": "brief-1"}, headers=heads["owner"])).json()["data"]
    assert owner == [{
        "recipient": "muhasebeci@example.com", "status": "failed", "attempts": 3, "sent_at": None,
        "reason": "550 muhasebeci@example.com mailbox unavailable",
    }]

    resp = await client.get(url, params={"briefing_id": "brief-1"}, headers=heads["viewer"])
    assert resp.status_code == 200
    assert resp.json()["data"] == [{"recipient": None, "status": "failed", "attempts": None, "sent_at": None, "reason": None}]
    assert "muhasebeci" not in resp.text


@pytest.mark.asyncio
@pytest.mark.parametrize("role", [r for r in ROLES if r not in ("viewer", "analyst")])
async def test_deliveries_are_unchanged_for_the_roles_that_may_read_them(client, role) -> None:
    org_id, heads = await _company(client, "acme", roles=ROLES)
    await _delivery(client, org_id, "brief-1")
    resp = await client.get(f"{P}/briefing/monday/deliveries", params={"briefing_id": "brief-1"}, headers=heads[role])
    assert resp.status_code == 200 and resp.json()["data"][0]["recipient"] == "muhasebeci@example.com"
