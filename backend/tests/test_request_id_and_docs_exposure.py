"""İstek kimliği (X-Request-ID) ve üretimde kapalı API dokümantasyonu."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, WebSocket
from fastapi.responses import StreamingResponse
from starlette.testclient import TestClient

from app.core.docs_exposure import docs_urls
from app.middleware.request_id import (
    RequestIDMiddleware,
    current_request_id,
    install_log_record_factory,
)

install_log_record_factory()
log = logging.getLogger("test.request_id")


def _app(**kw) -> FastAPI:
    app = FastAPI(**kw)
    app.add_middleware(RequestIDMiddleware)

    @app.get("/ok")
    async def ok():
        log.warning("inside handler")
        return {"id": current_request_id()}

    @app.get("/boom")
    async def boom():
        raise RuntimeError("boom")

    @app.get("/typed/{n}")
    async def typed(n: int):
        return {"n": n}

    @app.get("/stream")
    async def stream():
        async def gen():
            for i in range(3):
                yield f"chunk{i}\n"
                await asyncio.sleep(0)

        return StreamingResponse(gen(), media_type="text/plain")

    @app.get("/slow/{name}")
    async def slow(name: str):
        await asyncio.sleep(0.05 if name == "a" else 0.01)
        log.warning("slow %s", name)
        await asyncio.sleep(0.05)
        return {"id": current_request_id()}

    return app


@pytest.fixture
def client():
    return TestClient(_app(), raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("production", "demo", "hidden"),
    [(False, False, False), (True, False, True), (False, True, True)],
)
def test_docs_urls_follow_environment(production: bool, demo: bool, hidden: bool) -> None:
    settings = SimpleNamespace(use_sqlite=not production, demo_mode=demo)
    app = FastAPI(**docs_urls(settings))
    c = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert (c.get(path).status_code == 404) is hidden
    assert app.openapi()["openapi"]  # in-process schema (contract script) still works


def _real_app(monkeypatch: pytest.MonkeyPatch, **overrides):
    """Import a fresh app.main under the given settings (the startup guards are stubbed: they need production secrets)."""
    import importlib
    import sys

    import app.config as config
    import app.core.preflight as preflight

    original = sys.modules.get("app.main")
    patched = config.get_settings().model_copy(update=overrides)
    monkeypatch.setattr(config, "get_settings", lambda: patched)
    monkeypatch.setattr(type(patched), "validate_production_security", lambda self: None)
    monkeypatch.setattr(preflight, "enforce_or_exit", lambda *a, **k: None)
    sys.modules.pop("app.main", None)
    try:
        return importlib.import_module("app.main").app
    finally:
        if original is not None:
            sys.modules["app.main"] = original
        else:
            sys.modules.pop("app.main", None)


@pytest.mark.parametrize("overrides", [{"use_sqlite": False, "demo_mode": False}, {"use_sqlite": True, "demo_mode": True}])
def test_the_real_app_hides_docs_in_production_and_demo(monkeypatch: pytest.MonkeyPatch, overrides: dict) -> None:
    c = TestClient(_real_app(monkeypatch, **overrides))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404, path
    assert c.get("/health").status_code == 200


def test_the_real_app_serves_docs_in_the_test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    c = TestClient(_real_app(monkeypatch, use_sqlite=True, demo_mode=False))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 200, path


def test_request_id_is_cleared_after_a_request_and_after_a_failed_one() -> None:
    # Drive the middleware in this very task: TestClient runs the app in another thread and would hide a leak.
    async def good(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def bad(scope, receive, send):
        raise RuntimeError("boom")

    async def call(inner) -> None:
        scope = {"type": "http", "method": "GET", "path": "/", "headers": []}

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(_):
            return None

        try:
            await RequestIDMiddleware(inner)(scope, receive, send)
        except RuntimeError:
            pass

    async def run() -> list[str | None]:
        seen = [current_request_id()]
        await call(good)
        seen.append(current_request_id())
        await call(bad)
        seen.append(current_request_id())
        return seen

    assert asyncio.run(run()) == [None, None, None]


def test_request_id_of_tolerates_a_non_dict_state() -> None:
    from app.middleware.request_id import request_id_of

    assert request_id_of({"state": object()}) is None and request_id_of({}) is None


def test_generated_id_is_returned(client) -> None:
    r = client.get("/ok")
    rid = r.headers["x-request-id"]
    assert len(rid) == 32 and r.json()["id"] == rid


def test_safe_inbound_id_is_propagated(client) -> None:
    r = client.get("/ok", headers={"X-Request-ID": "abc-123_XYZ"})
    assert r.headers["x-request-id"] == "abc-123_XYZ" and r.json()["id"] == "abc-123_XYZ"


@pytest.mark.parametrize("bad", ["short", "x" * 500, "x" * 65, "abcdefgh ijkl", "abcdefgh<script>"])
def test_unsafe_inbound_id_is_replaced(client, bad: str) -> None:
    r = client.get("/ok", headers={"X-Request-ID": bad})
    assert r.headers["x-request-id"] != bad and len(r.headers["x-request-id"]) == 32


def test_newline_in_inbound_id_is_replaced() -> None:
    app = _app()

    async def run() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            # httpx refuses a newline in a header value, so hand the raw ASGI scope the bytes.
            sent: list[dict] = []
            scope = {
                "type": "http", "method": "GET", "path": "/ok", "raw_path": b"/ok", "query_string": b"",
                "headers": [(b"x-request-id", b"abcdefgh\r\nSet-Cookie: a=b")], "http_version": "1.1",
                "scheme": "http", "server": ("t", 80), "client": ("1.1.1.1", 1), "root_path": "",
            }

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(m):
                sent.append(m)

            await app(scope, receive, send)
            return sent[0]

    start = asyncio.run(run())
    values = [v.decode() for k, v in start["headers"] if k == b"x-request-id"]
    assert len(values) == 1 and len(values[0]) == 32 and "\n" not in values[0]


def test_id_on_404_422_500_with_id_in_500_body(client) -> None:
    assert len(client.get("/missing").headers["x-request-id"]) == 32
    assert len(client.get("/typed/abc").headers["x-request-id"]) == 32
    # The unhandled-500 case needs the app's own Exception handler: see the next test.


def test_main_app_500_body_and_header_carry_the_id() -> None:
    from app.main import app

    @app.get("/__rid_boom")
    async def _boom():
        raise RuntimeError("x")

    try:
        r = TestClient(app, raise_server_exceptions=False).get("/__rid_boom", headers={"X-Request-ID": "pilot-quote-0002"})
    finally:
        app.router.routes.pop()
    assert r.status_code == 500
    assert r.headers["x-request-id"] == "pilot-quote-0002"
    assert r.json()["request_id"] == "pilot-quote-0002" and r.json()["status_code"] == 500
    assert "RuntimeError" not in r.text


def test_id_on_streaming_response_and_body_intact(client) -> None:
    r = client.get("/stream")
    assert len(r.headers["x-request-id"]) == 32
    assert r.text == "chunk0\nchunk1\nchunk2\n"


def test_websocket_passes_through() -> None:
    app = _app()

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        await socket.send_text(current_request_id() or "none")
        await socket.receive_text()

    with TestClient(app).websocket_connect("/ws") as sock:
        assert len(sock.receive_text()) == 32
        sock.send_text("bye")


def test_id_is_in_captured_log_record(client, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="test.request_id"):
        r = client.get("/ok", headers={"X-Request-ID": "log-me-12345"})
    rec = next(x for x in caplog.records if x.getMessage() == "inside handler")
    assert rec.request_id == "log-me-12345" and r.headers["x-request-id"] == "log-me-12345"
    log.warning("outside any request")
    assert caplog.records[-1].request_id is None


def test_json_formatter_emits_request_id_field(client, caplog: pytest.LogCaptureFixture) -> None:
    import json

    from app.services.telemetry import JSONFormatter

    with caplog.at_level(logging.WARNING, logger="test.request_id"):
        client.get("/ok", headers={"X-Request-ID": "json-field-1"})
    rec = next(x for x in caplog.records if x.getMessage() == "inside handler")
    assert json.loads(JSONFormatter().format(rec))["request_id"] == "json-field-1"


def test_concurrent_requests_do_not_leak_ids(caplog: pytest.LogCaptureFixture) -> None:
    app = _app()

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            return await asyncio.gather(
                c.get("/slow/a", headers={"X-Request-ID": "request-aaaa"}),
                c.get("/slow/b", headers={"X-Request-ID": "request-bbbb"}),
            )

    with caplog.at_level(logging.WARNING, logger="test.request_id"):
        ra, rb = asyncio.run(run())
    assert (ra.headers["x-request-id"], ra.json()["id"]) == ("request-aaaa", "request-aaaa")
    assert (rb.headers["x-request-id"], rb.json()["id"]) == ("request-bbbb", "request-bbbb")
    by_msg = {r.getMessage(): r.request_id for r in caplog.records if r.getMessage().startswith("slow ")}
    assert by_msg == {"slow a": "request-aaaa", "slow b": "request-bbbb"}


# ── Real app: RequestIDMiddleware sits just inside CORS (CORS must stay outermost) ──


def _origin() -> str:
    from app.config import get_settings

    return get_settings().cors_origins[0]


def test_rate_limit_429_carries_request_id_and_cors(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.main import app
    from app.middleware import rate_limit

    async def no_redis(*a, **k):
        return None

    monkeypatch.setattr(rate_limit, "_check_rate_limit_redis", no_redis)
    monkeypatch.setattr(rate_limit, "_check_rate_limit", lambda *a, **k: (False, 0, 30))
    r = TestClient(app).get("/api/v1/anything", headers={"Origin": _origin(), "X-Request-ID": "limited-0001"})
    assert r.status_code == 429
    assert r.headers["x-request-id"] == "limited-0001"
    assert r.headers["access-control-allow-origin"] == _origin()
    assert "x-request-id" in r.headers["access-control-expose-headers"].lower()


def test_audited_404_carries_request_id_and_cors() -> None:
    from app.main import app

    r = TestClient(app).get("/api/v1/does-not-exist", headers={"Origin": _origin()})
    assert r.status_code in (401, 404)
    assert len(r.headers["x-request-id"]) == 32
    assert r.headers["access-control-allow-origin"] == _origin()


def test_cors_preflight_is_answered_outside_the_request_id_middleware() -> None:
    """Known and acceptable: CORS (outermost) answers a preflight itself, so it has no X-Request-ID and no log line."""
    from app.main import app

    r = TestClient(app).options(
        "/api/v1/auth/me", headers={"Origin": _origin(), "Access-Control-Request-Method": "GET"}
    )
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == _origin()
    assert "x-request-id" not in r.headers


def test_unhandled_500_has_header_body_and_log_line_with_the_id(caplog: pytest.LogCaptureFixture) -> None:
    from app.main import app

    @app.get("/__rid_boom2")
    async def _boom():
        raise RuntimeError("x")

    try:
        with caplog.at_level(logging.ERROR):
            r = TestClient(app, raise_server_exceptions=False).get(
                "/__rid_boom2", headers={"X-Request-ID": "boom-0000003", "Origin": _origin()}
            )
    finally:
        app.router.routes.pop()
    assert r.status_code == 500 and r.headers["x-request-id"] == "boom-0000003"
    assert r.json()["request_id"] == "boom-0000003"
    rec = next(x for x in caplog.records if "CRITICAL UNHANDLED ERROR" in x.getMessage())
    assert rec.request_id == "boom-0000003"
