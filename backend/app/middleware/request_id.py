"""Request ID: one opaque identifier per request, in the response header, in every log line and in 500 bodies.

Pure ASGI (not BaseHTTPMiddleware), so streaming, SSE, WebSocket and client-disconnect cancellation behave exactly as
without it. The ID is never derived from user data: it is either a strictly validated inbound `X-Request-ID`
(8-64 characters of [A-Za-z0-9_-], so no newline or control character can reach a header or a log line) or a
fresh uuid4 hex.
"""

from __future__ import annotations

import logging
import re
import uuid
from contextvars import ContextVar
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADER_NAME = "X-Request-ID"
_RAW_HEADER = HEADER_NAME.lower().encode("latin-1")
_SAFE = re.compile(r"[A-Za-z0-9_-]{8,64}", re.ASCII)

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def current_request_id() -> str | None:
    """The ID of the request being served in this context, or None outside a request."""
    return _request_id.get()


def request_id_of(scope: Scope) -> str | None:
    """The ID the middleware stored on the scope (it outlives the middleware's own contextvar reset)."""
    state = scope.get("state")
    return state.get("request_id") if isinstance(state, dict) else None


def bind_request_id(scope: Scope) -> str | None:
    """Re-bind a request's ID in this context. ServerErrorMiddleware runs the 500 handler outside our middleware."""
    rid = request_id_of(scope)
    if rid:
        _request_id.set(rid)
    return rid


def _inbound_id(scope: Scope) -> str | None:
    for name, value in scope.get("headers", ()):
        if name == _RAW_HEADER:
            candidate = value.decode("latin-1")
            return candidate if _SAFE.fullmatch(candidate) else None
    return None


class RequestIDMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        rid = _inbound_id(scope) or uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = rid
        token = _request_id.set(rid)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                MutableHeaders(scope=message)[HEADER_NAME] = rid
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            _request_id.reset(token)


_factory_installed = False


def install_log_record_factory() -> None:
    """Give every LogRecord a `request_id` attribute (None outside a request); the JSON formatter emits it as a field."""
    global _factory_installed
    if _factory_installed:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        record.request_id = _request_id.get()
        return record

    logging.setLogRecordFactory(factory)
    _factory_installed = True
