"""One-time WebSocket tickets: issued over an authenticated call, spent once, bound to user, company and channel."""
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio

from app.api import ws_auth
from app.core import redis_client
from app.services import ws_ticket
from app.services.ws_ticket import WsGrant
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.db_helpers import gecici_veritabani
from tests.test_websocket_access import ORG_A, ORG_B, _user


@pytest.fixture(autouse=True)
def _clean_store(monkeypatch):
    ws_ticket.reset_local()

    async def _no_redis():
        return None

    monkeypatch.setattr(ws_ticket, "get_redis", _no_redis)
    yield
    ws_ticket.reset_local()


class FakeRedis:
    """Just enough of redis.asyncio: SET with EX, atomic GETDEL."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.ttl: dict[str, int] = {}

    async def set(self, key, value, ex=None, nx=False):
        self.data[key] = value
        self.ttl[key] = ex
        return True

    async def getdel(self, key):
        return self.data.pop(key, None)


@pytest.mark.asyncio
async def test_a_ticket_is_valid_once_for_its_user_org_and_purpose() -> None:
    t = await ws_ticket.issue("u1", ORG_A, 3, "ws:alerts")
    grant = await ws_ticket.consume(t, "ws:alerts")
    assert grant == WsGrant("u1", ORG_A, 3)
    assert await ws_ticket.consume(t, "ws:alerts") is None  # reused


@pytest.mark.asyncio
async def test_tickets_are_random_and_unknown_ones_fail() -> None:
    a = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat")
    b = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat")
    assert a != b and len(a) >= 40
    for bad in (None, "", "nope", "x" * 500, a + "0"):
        assert await ws_ticket.consume(bad, "ws:chat") is None
    assert await ws_ticket.consume(a, "ws:unknown") is None
    with pytest.raises(ValueError):
        await ws_ticket.issue("u1", ORG_A, 0, "stream")


@pytest.mark.asyncio
async def test_an_expired_ticket_is_refused(monkeypatch) -> None:
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat")
    real = ws_ticket.time.monotonic()
    monkeypatch.setattr(ws_ticket.time, "monotonic", lambda: real + ws_ticket.TTL_SECONDS + 1)
    assert await ws_ticket.consume(t, "ws:chat") is None
    assert ws_ticket.TTL_SECONDS <= 60


@pytest.mark.asyncio
async def test_a_ticket_for_another_purpose_is_refused_and_burned() -> None:
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat")
    assert await ws_ticket.consume(t, "ws:alerts") is None
    assert await ws_ticket.consume(t, "ws:chat") is None  # the wrong-purpose try spent it


@pytest.mark.asyncio
async def test_with_redis_the_ticket_is_stored_hashed_with_a_ttl_and_deleted_on_use(monkeypatch) -> None:
    fake = FakeRedis()

    async def _redis():
        return fake

    monkeypatch.setattr(ws_ticket, "get_redis", _redis)
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:alerts")
    assert not ws_ticket._local  # nothing kept in the process
    (key,) = fake.data
    assert t not in key and fake.ttl[key] == ws_ticket.TTL_SECONDS
    # another worker (no shared memory, same broker) can spend it, and only once
    assert (await ws_ticket.consume(t, "ws:alerts")).user_id == "u1"
    assert fake.data == {}
    assert await ws_ticket.consume(t, "ws:alerts") is None


@pytest.mark.asyncio
async def test_a_broker_failure_falls_back_to_this_process(monkeypatch) -> None:
    class Broken:
        async def set(self, *a, **k):
            raise ConnectionError("down")

        async def getdel(self, *a, **k):
            raise ConnectionError("down")

    async def _redis():
        return Broken()

    monkeypatch.setattr(ws_ticket, "get_redis", _redis)
    monkeypatch.setattr(redis_client, "mark_unavailable", lambda exc=None: None)
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat")
    assert (await ws_ticket.consume(t, "ws:chat")).user_id == "u1"
    assert await ws_ticket.consume(t, "ws:chat") is None


@pytest.mark.asyncio
async def test_the_websocket_caller_spends_the_ticket_and_rechecks_the_user(monkeypatch) -> None:
    async with gecici_veritabani() as maker:
        monkeypatch.setattr(ws_auth, "session_factory", lambda: maker)
        user = await _user(maker, org_id=ORG_A)
        t = await ws_ticket.issue(user.id, ORG_A, 0, "ws:alerts")
        assert (await ws_auth.websocket_caller(t, None, purpose="ws:alerts")).id == user.id
        assert await ws_auth.websocket_caller(t, None, purpose="ws:alerts") is None

        # a ticket minted for another company's id does not match the user's actual one
        wrong_org = await ws_ticket.issue(user.id, ORG_B, 0, "ws:alerts")
        assert await ws_auth.websocket_caller(wrong_org, None, purpose="ws:alerts") is None
        # the chat ticket does not open the alerts socket
        chat = await ws_ticket.issue(user.id, ORG_A, 0, "ws:chat")
        assert await ws_auth.websocket_caller(chat, None, purpose="ws:alerts") is None
        # an already-open socket re-checks its grant without spending anything
        grant = WsGrant(user.id, ORG_A, 0)
        assert (await ws_auth.websocket_caller(grant, None)).id == user.id
        assert (await ws_auth.websocket_caller(grant, None)).id == user.id


# ── the HTTP endpoint ────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest.mark.asyncio
async def test_issuing_needs_a_signed_in_user_and_a_known_channel(client) -> None:
    assert (await client.post("/api/v1/ws/ticket", json={"channel": "alerts"})).status_code == 401
    headers, org_id, user_id = await kullanici(client, "a@example.com")
    assert (await client.post("/api/v1/ws/ticket", headers=headers, json={"channel": "other"})).status_code == 422
    assert (await client.post("/api/v1/ws/ticket", headers=headers, json={})).status_code == 422

    r = await client.post("/api/v1/ws/ticket", headers=headers, json={"channel": "alerts"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["expires_in"] == ws_ticket.TTL_SECONDS
    # the ticket is the user's, in the user's own company, for the alerts channel only
    assert await ws_ticket.consume(data["ticket"], "ws:chat") is None
    r2 = await client.post("/api/v1/ws/ticket", headers=headers, json={"channel": "alerts"})
    assert await ws_ticket.consume(r2.json()["data"]["ticket"], "ws:alerts") == WsGrant(user_id, org_id, 0)


@pytest.mark.asyncio
async def test_a_viewer_may_ask_for_a_ticket(client) -> None:
    headers, _org, _uid = await kullanici(client, "v@example.com", role="viewer")
    r = await client.post("/api/v1/ws/ticket", headers=headers, json={"channel": "chat"})
    assert r.status_code == 200


@pytest.mark.asyncio
async def test_one_users_ticket_never_names_another_org(client) -> None:
    ha, org_a, ua = await kullanici(client, "a@example.com")
    hb, org_b, ub = await kullanici(client, "b@example.com")
    ta = (await client.post("/api/v1/ws/ticket", headers=ha, json={"channel": "alerts"})).json()["data"]["ticket"]
    tb = (await client.post("/api/v1/ws/ticket", headers=hb, json={"channel": "alerts"})).json()["data"]["ticket"]
    assert (await ws_ticket.consume(ta, "ws:alerts")) == WsGrant(ua, org_a, 0)
    assert (await ws_ticket.consume(tb, "ws:alerts")) == WsGrant(ub, org_b, 0)
    assert uuid.UUID(ua) != uuid.UUID(ub)
