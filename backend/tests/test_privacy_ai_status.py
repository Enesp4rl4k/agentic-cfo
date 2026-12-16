"""Every sentence about whether company data goes to a language model derives from the server's own setting.

`GET /privacy/overview` carries `ai` ({enabled, mode, provider_host}) for every role, from the same decision
`/org/me` reports as `ai_enabled` (LLM_DATA_MODE and the company's choice). Off: no provider is named."""
from __future__ import annotations

import pytest_asyncio

from app.config import get_settings
from tests.api_helpers import bellek_istemcisi, kullanici


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _both(client, headers):
    overview = (await client.get("/api/v1/privacy/overview", headers=headers)).json()["data"]
    me = (await client.get("/api/v1/org/me", headers=headers)).json()["data"]
    return overview["ai"], me["ai_enabled"]


async def test_off_names_no_provider_and_agrees_with_org_me(client, monkeypatch) -> None:
    headers, _, _ = await kullanici(client, "aistat-off@example.com", role="owner")
    monkeypatch.setattr(get_settings(), "llm_data_mode", "off")
    monkeypatch.setattr(get_settings(), "llm_base_url", "https://llm.example.test")
    ai, enabled = await _both(client, headers)
    assert ai == {"enabled": False, "mode": "off", "provider_host": None, "provider_is_local": False}
    assert enabled is False


async def test_on_names_the_mode_and_the_provider_as_configured(client, monkeypatch) -> None:
    headers, _, _ = await kullanici(client, "aistat-on@example.com", role="owner")
    monkeypatch.setattr(get_settings(), "llm_data_mode", "masked")
    monkeypatch.setattr(get_settings(), "llm_base_url", "https://llm.example.test")
    ai, enabled = await _both(client, headers)
    assert (ai["enabled"], ai["mode"], ai["provider_host"]) == (True, "masked", "llm.example.test")
    assert enabled is True


async def test_every_role_sees_it_not_only_the_owner(client, monkeypatch) -> None:
    headers, _, _ = await kullanici(client, "aistat-analyst@example.com", role="analyst")
    monkeypatch.setattr(get_settings(), "llm_data_mode", "off")
    data = (await client.get("/api/v1/privacy/overview", headers=headers)).json()["data"]
    assert data["ai"]["enabled"] is False and data["ai_egress"] is None
