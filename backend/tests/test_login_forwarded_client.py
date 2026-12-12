"""Sign-in is made by the frontend container: the customer's address it forwards chooses the login bucket.

`authorize()` in the Next.js server calls `/auth/login` itself (frontend/src/lib/auth.ts). In the production stack that
call arrives from the frontend container, the one hop `TRUSTED_PROXY_COUNT=1` names; the address it puts in
`X-Forwarded-For` is the customer's. A peer that is not ours must not be able to choose its bucket this way.
"""
from __future__ import annotations

import pytest

from app.config import get_settings
from app.middleware.rate_limit import _counters


async def _wrong_login(client, forwarded: str | None, email: str = "nobody@example.com"):
    headers = {"X-Forwarded-For": forwarded} if forwarded else {}
    return await client.post("/api/v1/auth/login", headers=headers, json={"email": email, "password": "yanlis-Sifre-1!"})


@pytest.mark.asyncio
async def test_two_customers_behind_the_frontend_get_separate_login_buckets(client, monkeypatch):
    _counters.clear()
    monkeypatch.setattr(get_settings(), "trusted_proxy_count", 1)
    monkeypatch.setattr(get_settings(), "trusted_proxy_cidrs", "")

    first = [(await _wrong_login(client, "198.51.100.7")).status_code for _ in range(6)]
    assert first == [401, 401, 401, 401, 401, 429], "one customer is limited after 5 tries a minute"
    limited = await _wrong_login(client, "198.51.100.7")
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) >= 1

    # Another customer, same frontend container as the peer: untouched.
    assert (await _wrong_login(client, "198.51.100.8")).status_code == 401


@pytest.mark.asyncio
async def test_a_header_from_a_peer_that_is_not_ours_does_not_choose_the_bucket(client, monkeypatch):
    """The test client's peer is 127.0.0.1; only 172.16.0.0/12 is trusted, so the header is ignored."""
    _counters.clear()
    monkeypatch.setattr(get_settings(), "trusted_proxy_count", 0)
    monkeypatch.setattr(get_settings(), "trusted_proxy_cidrs", "172.16.0.0/12")

    codes = [(await _wrong_login(client, f"203.0.113.{i}")).status_code for i in range(1, 7)]
    assert codes == [401, 401, 401, 401, 401, 429], "a new forged address every time still ends in one bucket"


@pytest.mark.asyncio
async def test_without_any_trusted_proxy_the_header_is_ignored_too(client, monkeypatch):
    _counters.clear()
    monkeypatch.setattr(get_settings(), "trusted_proxy_count", 0)
    monkeypatch.setattr(get_settings(), "trusted_proxy_cidrs", "")

    codes = [(await _wrong_login(client, f"203.0.113.{i}")).status_code for i in range(1, 7)]
    assert codes[-1] == 429
