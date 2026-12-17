"""Local pilot mode: refuse any peer that is not this computer (pure ASGI).

The start script binds uvicorn to 127.0.0.1, so no other machine can connect anyway. This is the second lock: if the
mode is active and a request still arrives from a non-loopback address (a mis-bound socket, a port forward made on
purpose), it is answered 403 and nothing runs. Does nothing when the mode is off.
"""
from __future__ import annotations

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.local_pilot import active, is_loopback

_BODY = '{"data": null, "error": "Yerel pilot kipinde yalnızca bu bilgisayardan erişilebilir."}'.encode()


class LocalPilotGuardMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket") and active():
            client = scope.get("client")
            if not (client and is_loopback(str(client[0]))):
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                    return
                await send({"type": "http.response.start", "status": 403,
                            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(_BODY)).encode())]})
                await send({"type": "http.response.body", "body": _BODY})
                return
        await self.app(scope, receive, send)
