"""WebSocket routes authenticate and stay inside the caller's organisation.

`tests/test_route_access.py` walks every HTTP route and asks whether it checks
who is calling. WebSocket routes have no HTTP method, so that walk skipped them,
and both of the app's sockets were open:

- `/ws/alerts/{org_id}` accepted a connection with no token, and with a token
  never compared the token's organisation with the one in the path — anyone
  could listen to any company's live alerts.
- `/ws/chat` took no token at all and grounded its answer in whatever `job_id`
  and `org_id` the client sent.
"""
from __future__ import annotations

import inspect
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api import ws_auth, ws_stream
from app.main import app
from app.models.analysis_job import AnalysisJob
from app.models.organization import Organization
from app.models.user import User
from app.services.auth import create_access_token
from app.services.ws_ticket import WsGrant
from tests.api_helpers import no_company_erased
from tests.db_helpers import gecici_veritabani

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())
# A fixed far-future expiry (2100-01-01). Never `now + 1800` at import: collection happens once, a full run takes
# longer than that, and later tests would present an already-expired grant (flaky refusals of a valid ticket).
LATER = 4_102_444_800


def _flat(routes):
    for r in routes:
        if hasattr(r, "effective_candidates"):
            yield from _flat(r.effective_candidates())
        else:
            yield r


def _websocket_routes() -> list[Any]:
    out = []
    for r in _flat(app.routes):
        original = getattr(r, "original_route", r)
        if type(original).__name__ == "APIWebSocketRoute":
            out.append(original)
    return out


def test_the_websocket_walk_finds_the_sockets() -> None:
    """If the walk finds nothing, the test below passes vacuously."""
    paths = {r.path for r in _websocket_routes()}
    assert {"/ws/alerts/{org_id}", "/ws/chat"} <= paths


def test_every_websocket_route_authenticates() -> None:
    offenders = [
        r.path for r in _websocket_routes()
        if "ws_auth.websocket_caller(" not in inspect.getsource(r.endpoint)
    ]
    assert not offenders, (
        "kimlik doğrulamasız WebSocket rotası — ws_auth.websocket_caller(token) "
        "ile çağıranı çözün:\n  " + "\n  ".join(offenders)
    )


# ── the token rules ──────────────────────────────────────────────────────────

async def _user(maker, *, org_id: str | None, active: bool = True) -> User:
    async with maker() as db:
        if org_id and await db.get(Organization, org_id) is None:
            db.add(Organization(id=org_id, name=f"Org {org_id[:6]}", slug=org_id))
        user = User(
            email=f"{uuid.uuid4().hex[:8]}@example.com",
            hashed_password="x",
            full_name="T",
            org_id=org_id,
            is_active=active,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user


@pytest.mark.asyncio
async def test_only_an_active_current_users_grant_identifies_a_caller() -> None:
    async with gecici_veritabani() as maker:
        user = await _user(maker, org_id=ORG_A)
        inactive = await _user(maker, org_id=ORG_A, active=False)
        async with maker() as db:
            grant = WsGrant(user.id, ORG_A, 0, LATER)
            assert (await ws_auth.user_for_grant(db, grant)).id == user.id
            assert await ws_auth.user_for_grant(db, None) is None
            # the session that opened the socket has ended / is about to
            assert await ws_auth.user_for_grant(db, WsGrant(user.id, ORG_A, 0, int(ws_auth.now_epoch()) - 1)) is None
            assert await ws_auth.user_for_grant(db, WsGrant(user.id, ORG_A, 0, 0)) is None
            assert (await ws_auth.user_for_grant(db, WsGrant(user.id, ORG_A, 0, int(ws_auth.now_epoch()) + 5))).id == user.id
            assert await ws_auth.user_for_grant(db, WsGrant(inactive.id, ORG_A, 0, LATER)) is None
            assert await ws_auth.user_for_grant(db, WsGrant(str(uuid.uuid4()), ORG_A, 0, LATER)) is None
            # a password reset (token version) or a switch of company ends the grant
            assert await ws_auth.user_for_grant(db, WsGrant(user.id, ORG_A, 1, LATER)) is None
            assert await ws_auth.user_for_grant(db, WsGrant(user.id, ORG_B, 0, LATER)) is None
            assert await ws_auth.user_for_grant(db, WsGrant(user.id, None, 0, LATER)) is None


# ── the routes ───────────────────────────────────────────────────────────────

def _as(monkeypatch, user: Any) -> None:
    async def _caller(ticket: Any, ip: str | None = None, *, purpose: str = "ws:alerts") -> Any:
        return user if ticket else None
    monkeypatch.setattr(ws_auth, "websocket_caller", _caller)


def _refused(path: str) -> int:
    with pytest.raises(WebSocketDisconnect) as exc:
        with TestClient(app).websocket_connect(path) as ws:
            ws.receive_text()
    return exc.value.code


def test_alerts_without_a_token_are_refused(monkeypatch) -> None:
    _as(monkeypatch, SimpleNamespace(id="u1", org_id=ORG_A))
    assert _refused(f"/api/v1/ws/alerts/{ORG_A}") == ws_auth.REFUSED


def test_alerts_for_another_organisation_are_refused(monkeypatch) -> None:
    _as(monkeypatch, SimpleNamespace(id="u1", org_id=ORG_A))
    assert _refused(f"/api/v1/ws/alerts/{ORG_B}?ticket=t") == ws_auth.REFUSED


def test_alerts_for_ones_own_organisation_connect(monkeypatch) -> None:
    _as(monkeypatch, SimpleNamespace(id="u1", org_id=ORG_A))
    with TestClient(app).websocket_connect(f"/api/v1/ws/alerts/{ORG_A}?ticket=t") as ws:
        assert ws.receive_json()["type"] == "connected"


async def _socket_outcome(path: str, query: str) -> tuple[bool, int | None]:
    """Drive the real ASGI app with a WebSocket scope in this event loop: (accepted?, close code)."""
    import asyncio

    scope = {
        "type": "websocket", "asgi": {"version": "3.0"}, "http_version": "1.1", "scheme": "ws",
        "path": path, "raw_path": path.encode(), "query_string": query.encode(), "headers": [],
        "client": ("127.0.0.1", 50000), "server": ("testserver", 80), "subprotocols": [],
    }
    inbox: list[dict[str, Any]] = [{"type": "websocket.connect"}]
    out: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        if inbox:
            return inbox.pop(0)
        await asyncio.sleep(0.05)
        return {"type": "websocket.disconnect", "code": 1000}

    async def send(message: dict[str, Any]) -> None:
        out.append(message)

    await app(scope, receive, send)
    closes = [m.get("code") for m in out if m["type"] == "websocket.close"]
    return any(m["type"] == "websocket.accept" for m in out), (closes[0] if closes else None)


@pytest.mark.asyncio
async def test_the_session_token_in_the_url_is_refused(monkeypatch) -> None:
    """The old `?token=` is not a way in any more (no compatibility path): it would be logged by the proxy.

    The caller is real: an active, verified user in the database with a valid access token for their own company.
    Anything less is refused whatever the code does, which proves nothing.
    """
    async with gecici_veritabani() as maker:
        monkeypatch.setattr(ws_auth, "session_factory", lambda: maker)
        no_company_erased(monkeypatch)
        user = await _user(maker, org_id=ORG_A)
        jwt = create_access_token(user.id, user.email, "analyst")
        for path in (f"/api/v1/ws/alerts/{ORG_A}", "/api/v1/ws/chat"):
            for query in (f"token={jwt}", f"ticket={jwt}", f"token={jwt}&ticket=nope"):
                assert await _socket_outcome(path, query) == (False, ws_auth.REFUSED), (path, query)
        # control: the same user, with a real one-time ticket, does get in (so the driver can tell the difference)
        from app.services import ws_ticket

        ticket = await ws_ticket.issue(user.id, ORG_A, 0, "ws:alerts", LATER)
        accepted, _code = await _socket_outcome(f"/api/v1/ws/alerts/{ORG_A}", f"ticket={ticket}")
        assert accepted


def test_chat_without_a_token_is_refused(monkeypatch) -> None:
    _as(monkeypatch, SimpleNamespace(id="u1", org_id=ORG_A))
    assert _refused("/api/v1/ws/chat") == ws_auth.REFUSED


@pytest.mark.asyncio
async def test_chat_grounds_only_in_the_callers_own_job(monkeypatch) -> None:
    """Another organisation's job reaches grounding as None; the caller's own passes."""
    async with gecici_veritabani() as maker:
        caller = await _user(maker, org_id=ORG_A)
        other = await _user(maker, org_id=ORG_B)
        async with maker() as db:
            theirs = AnalysisJob(
                user_id=other.id, org_id=ORG_B, filename="b.csv", file_path="b.csv", file_type="csv",
            )
            mine = AnalysisJob(
                user_id=caller.id, org_id=ORG_A, filename="a.csv", file_path="a.csv", file_type="csv",
            )
            db.add_all([theirs, mine])
            await db.commit()

        monkeypatch.setattr("app.database.session_factory", lambda: maker)
        grounded: list[dict[str, Any]] = []

        async def _prepare(**kwargs: Any) -> None:
            grounded.append(kwargs)
            return None

        monkeypatch.setattr("app.services.chat_grounding.prepare_grounded_chat", _prepare)

        await ws_stream._build_chat_prompt("nakit?", theirs.id, ORG_A, caller)
        assert grounded[-1]["job_id"] is None
        assert grounded[-1]["org_id"] == ORG_A

        await ws_stream._build_chat_prompt("nakit?", mine.id, ORG_A, caller)
        assert grounded[-1]["job_id"] == mine.id

        await ws_stream._build_chat_prompt("nakit?", str(uuid.uuid4()), ORG_A, caller)
        assert grounded[-1]["job_id"] is None
