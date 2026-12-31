"""One-time WebSocket tickets: issued over an authenticated call, spent once, bound to user, company and channel."""
from __future__ import annotations

import asyncio
import uuid

import pytest
import pytest_asyncio

from app.api import ws_alerts, ws_auth
from app.core import redis_client
from app.services import ws_ticket
from app.services.auth import decode_token
from app.services.ws_ticket import WsGrant
from tests.api_helpers import bellek_istemcisi, kullanici, no_company_erased
from tests.db_helpers import gecici_veritabani
from tests.test_websocket_access import LATER, ORG_A, ORG_B, _user


@pytest.fixture(autouse=True)
def _clean_store(monkeypatch):
    ws_ticket.reset_local()
    no_company_erased(monkeypatch)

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
    t = await ws_ticket.issue("u1", ORG_A, 3, "ws:alerts", LATER)
    grant = await ws_ticket.consume(t, "ws:alerts")
    assert grant == WsGrant("u1", ORG_A, 3, LATER)
    assert await ws_ticket.consume(t, "ws:alerts") is None  # reused


@pytest.mark.asyncio
async def test_tickets_are_random_and_unknown_ones_fail() -> None:
    a = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat", LATER)
    b = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat", LATER)
    assert a != b and len(a) >= 40
    for bad in (None, "", "nope", "x" * 500, a + "0"):
        assert await ws_ticket.consume(bad, "ws:chat") is None
    assert await ws_ticket.consume(a, "ws:unknown") is None
    with pytest.raises(ValueError):
        await ws_ticket.issue("u1", ORG_A, 0, "stream", LATER)


@pytest.mark.asyncio
async def test_an_expired_ticket_is_refused(monkeypatch) -> None:
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat", LATER)
    real = ws_ticket.time.monotonic()
    monkeypatch.setattr(ws_ticket.time, "monotonic", lambda: real + ws_ticket.TTL_SECONDS + 1)
    assert await ws_ticket.consume(t, "ws:chat") is None
    assert ws_ticket.TTL_SECONDS <= 60


@pytest.mark.asyncio
async def test_a_ticket_for_another_purpose_is_refused_and_burned() -> None:
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat", LATER)
    assert await ws_ticket.consume(t, "ws:alerts") is None
    assert await ws_ticket.consume(t, "ws:chat") is None  # the wrong-purpose try spent it


@pytest.mark.asyncio
async def test_with_redis_the_ticket_is_stored_hashed_with_a_ttl_and_deleted_on_use(monkeypatch) -> None:
    fake = FakeRedis()

    async def _redis():
        return fake

    monkeypatch.setattr(ws_ticket, "get_redis", _redis)
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:alerts", LATER)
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
    t = await ws_ticket.issue("u1", ORG_A, 0, "ws:chat", LATER)
    assert (await ws_ticket.consume(t, "ws:chat")).user_id == "u1"
    assert await ws_ticket.consume(t, "ws:chat") is None


@pytest.mark.asyncio
async def test_the_websocket_caller_spends_the_ticket_and_rechecks_the_user(monkeypatch) -> None:
    async with gecici_veritabani() as maker:
        monkeypatch.setattr(ws_auth, "session_factory", lambda: maker)
        user = await _user(maker, org_id=ORG_A)
        t = await ws_ticket.issue(user.id, ORG_A, 0, "ws:alerts", LATER)
        assert (await ws_auth.websocket_caller(t, None, purpose="ws:alerts")).id == user.id
        assert await ws_auth.websocket_caller(t, None, purpose="ws:alerts") is None

        # a ticket minted for another company's id does not match the user's actual one
        wrong_org = await ws_ticket.issue(user.id, ORG_B, 0, "ws:alerts", LATER)
        assert await ws_auth.websocket_caller(wrong_org, None, purpose="ws:alerts") is None
        # the chat ticket does not open the alerts socket
        chat = await ws_ticket.issue(user.id, ORG_A, 0, "ws:chat", LATER)
        assert await ws_auth.websocket_caller(chat, None, purpose="ws:alerts") is None
        # an already-open socket re-checks its grant without spending anything
        grant = WsGrant(user.id, ORG_A, 0, LATER)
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
    assert data["org_id"] == org_id  # the page checks this is the company it is showing
    # the ticket is the user's, in the user's own company, for the alerts channel only
    assert await ws_ticket.consume(data["ticket"], "ws:chat") is None
    r2 = await client.post("/api/v1/ws/ticket", headers=headers, json={"channel": "alerts"})
    grant = await ws_ticket.consume(r2.json()["data"]["ticket"], "ws:alerts")
    # the socket may live exactly as long as the access token it was asked for with: never longer
    jwt_exp = decode_token(headers["Authorization"].split()[1])["exp"]
    assert grant == WsGrant(user_id, org_id, 0, jwt_exp)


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
    ga, gb = await ws_ticket.consume(ta, "ws:alerts"), await ws_ticket.consume(tb, "ws:alerts")
    assert (ga.user_id, ga.org_id) == (ua, org_a)
    assert (gb.user_id, gb.org_id) == (ub, org_b)
    assert uuid.UUID(ua) != uuid.UUID(ub)


@pytest.mark.asyncio
async def test_an_api_key_cannot_get_a_ticket(client) -> None:
    """Sockets are for signed-in sessions: an API key could never open one, and still cannot."""
    headers, _org, _uid = await kullanici(client, "k@example.com")
    made = await client.post("/api/v1/auth/api-key", headers=headers)
    key = made.json()["data"]["api_key"]
    # the key itself is a valid credential for ordinary calls ...
    assert (await client.get("/api/v1/auth/me", headers={"X-API-Key": key})).status_code == 200
    # ... but not for a socket ticket
    r = await client.post("/api/v1/ws/ticket", headers={"X-API-Key": key}, json={"channel": "chat"})
    assert r.status_code == 401
    assert "ticket" not in r.text


# ── the socket ends with the session that opened it ──────────────────────────

class _FeedSocket:
    client = None
    headers: dict = {}

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed: int | None = None
        self.reason: str | None = None
        self._done = asyncio.Event()

    async def accept(self) -> None:
        return None

    async def send_text(self, text: str) -> None:
        self.sent.append(text)

    async def receive_text(self) -> str:
        from starlette.websockets import WebSocketDisconnect

        await self._done.wait()
        raise WebSocketDisconnect()

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        self.closed = code
        self.reason = reason
        self._done.set()


async def _run_feed(monkeypatch, *, lifetime: int, jump: int) -> _FeedSocket:
    """Open the alerts feed on a ticket good for `lifetime` s; the first heartbeat wake-up finds the clock `jump` s later."""
    async with gecici_veritabani() as maker:
        monkeypatch.setattr(ws_auth, "session_factory", lambda: maker)
        user = await _user(maker, org_id=ORG_A)
        ticket = await ws_ticket.issue(user.id, ORG_A, 0, "ws:alerts", int(ws_auth.now_epoch()) + lifetime)
        real_time, real_sleep = ws_auth.now_epoch, asyncio.sleep
        calls = {"n": 0}

        async def fast_sleep(_s: float) -> None:
            calls["n"] += 1
            if calls["n"] == 1:
                monkeypatch.setattr(ws_auth, "now_epoch", lambda: real_time() + jump)
            await real_sleep(0)
            if calls["n"] > 3:  # the session is still good: end the test, not the feed
                sock.closed = sock.closed or -1
                sock._done.set()

        monkeypatch.setattr(asyncio, "sleep", fast_sleep)
        sock = _FeedSocket()
        await ws_alerts.ws_alerts(ORG_A, sock, ticket)  # type: ignore[arg-type]
        return sock


@pytest.mark.asyncio
async def test_the_alerts_feed_ends_when_the_access_token_would_have_expired(monkeypatch) -> None:
    sock = await _run_feed(monkeypatch, lifetime=60, jump=61)
    assert sock.closed == ws_auth.REFUSED
    assert sock.reason == "session_expired"


@pytest.mark.asyncio
async def test_the_alerts_feed_of_a_removed_member_closes_without_the_expiry_reason(monkeypatch) -> None:
    """Removal is not expiry even when the session has also run out: no page may reconnect on it."""
    async with gecici_veritabani() as maker:
        monkeypatch.setattr(ws_auth, "session_factory", lambda: maker)
        user = await _user(maker, org_id=ORG_A)
        ticket = await ws_ticket.issue(user.id, ORG_A, 0, "ws:alerts", int(ws_auth.now_epoch()) + 60)
        real_time, real_sleep = ws_auth.now_epoch, asyncio.sleep

        async def fast_sleep(_s: float) -> None:
            async with maker() as db:  # after the connect: the member leaves the company ...
                (await db.get(type(user), user.id)).org_id = None
                await db.commit()
            monkeypatch.setattr(ws_auth, "now_epoch", lambda: real_time() + 61)  # ... and the session has run out too
            await real_sleep(0)

        monkeypatch.setattr(asyncio, "sleep", fast_sleep)
        sock = _FeedSocket()
        await ws_alerts.ws_alerts(ORG_A, sock, ticket)  # type: ignore[arg-type]
        assert sock.closed == ws_auth.REFUSED and sock.reason is None



@pytest.mark.asyncio
async def test_the_alerts_feed_stays_open_just_before_expiry(monkeypatch) -> None:
    sock = await _run_feed(monkeypatch, lifetime=60, jump=50)
    assert sock.closed == -1  # only our own end-of-test marker, never a refusal
    assert any('"heartbeat"' in m for m in sock.sent)


@pytest.mark.asyncio
async def test_the_heartbeat_has_stopped_when_the_alerts_feed_returns(monkeypatch) -> None:
    """The handler cancels its heartbeat and waits for it: a heartbeat cut in the middle of its database question and
    left behind was cancelled a second time when the loop closed, while it was still giving the connection back."""
    await _run_feed(monkeypatch, lifetime=60, jump=50)
    left = [t for t in asyncio.all_tasks() if getattr(t.get_coro(), "__name__", "") == "_heartbeat" and not t.done()]
    assert left == []


def test_a_missing_expiry_counts_as_ended() -> None:
    assert ws_auth.expired(None) and ws_auth.expired(0)
    assert ws_auth.expired(ws_auth.now_epoch() - 1) and not ws_auth.expired(ws_auth.now_epoch() + 30)


# ── a company being erased gets no ticket ────────────────────────────────────

@pytest.mark.asyncio
async def test_no_ticket_is_issued_for_an_erased_company(monkeypatch) -> None:
    from app.services.privacy import tombstone

    asked: list[tuple] = []

    async def refuse(*names):
        asked.append(names)
        return False

    monkeypatch.setattr(tombstone, "redis_write_allowed", refuse)
    with pytest.raises(ws_ticket.TicketRefused):
        await ws_ticket.issue("u1", ORG_A, 0, "ws:chat", LATER)
    assert asked == [(ORG_A,)] and not ws_ticket._local


@pytest.mark.asyncio
async def test_the_endpoint_refuses_a_ticket_for_an_erased_company(client, monkeypatch) -> None:
    from app.services.privacy import tombstone

    headers, _org, _uid = await kullanici(client, "e@example.com")

    async def refuse(*names):
        return False

    monkeypatch.setattr(tombstone, "redis_write_allowed", refuse)
    r = await client.post("/api/v1/ws/ticket", headers=headers, json={"channel": "chat"})
    assert r.status_code == 403 and "ticket" not in r.text
