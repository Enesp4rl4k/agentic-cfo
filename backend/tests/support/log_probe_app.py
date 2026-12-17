"""The real API app (`app.main:app`) plus routes that fail on purpose with invented customer data in the message.

Run by `tests/test_log_privacy_entrypoints.py` as `python -m uvicorn tests.support.log_probe_app:app`: the real server
process, the real startup (`initialize_telemetry`, `init_sentry`, the exception handlers), uvicorn's own log handlers.
Sentry's transport is replaced by one that appends every envelope to the file named by PROBE_SENTRY_FILE; nothing leaves
the machine. Never imported by the application.
"""
from __future__ import annotations

import json
import os

import sentry_sdk
from sentry_sdk.transport import Transport

CANARIES = json.loads(os.environ.get("PROBE_CANARIES", "{}"))


class _FileTransport(Transport):
    def __init__(self, options: dict | None = None) -> None:
        super().__init__(options)
        self._path = os.environ["PROBE_SENTRY_FILE"]

    def capture_envelope(self, envelope) -> None:  # type: ignore[no-untyped-def]
        with open(self._path, "a", encoding="utf-8") as fh:
            for item in envelope.items:
                fh.write(json.dumps(item.payload.json, default=str) + "\n")


_real_init = sentry_sdk.init


def _init(*args, **kwargs):  # type: ignore[no-untyped-def]
    kwargs["transport"] = _FileTransport
    return _real_init(*args, **kwargs)


sentry_sdk.init = _init  # type: ignore[assignment]

from app.main import app


@app.get("/__probe/unhandled")
async def _unhandled():
    raise ValueError(f"cannot read {_row()!r}")


def _row() -> str:
    return f"{CANARIES['name']} | {CANARIES['iban']} | {CANARIES['amount']} | {CANARIES['description']}"


@app.get("/__probe/database")
async def _database():
    import sqlalchemy as sa

    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("create table t (slug text unique, note text)"))
        conn.execute(sa.text("insert into t values (:s, :n)"), {"s": CANARIES["name"], "n": CANARIES["description"]})
        conn.execute(sa.text("insert into t values (:s, :n)"), {"s": CANARIES["name"], "n": CANARIES["amount"]})


@app.get("/__probe/pydantic")
async def _pydantic():
    from pydantic import BaseModel

    class Row(BaseModel):
        amount: float

    Row.model_validate({"amount": _row()})


@app.get("/__probe/external")
async def _external():
    import httpx

    transport = httpx.MockTransport(lambda request: httpx.Response(422, json={"detail": _row()}))
    async with httpx.AsyncClient(transport=transport) as client:
        response = await client.get(f"https://erp.example.invalid/v1/rows?iban={CANARIES['iban']}&amount={CANARIES['amount']}")
        response.raise_for_status()


@app.get("/__probe/background")
async def _background():
    from app.core.background import spawn

    async def work() -> None:
        raise ValueError(f"cannot read {_row()!r}")

    spawn(work(), name="statement-import")
    return {"started": True}


@app.get("/__probe/caught")
async def _caught():
    import logging

    log = logging.getLogger("app.api.probe")
    try:
        raise ValueError(f"cannot read {_row()!r}")
    except ValueError as exc:
        log.exception("failed")
        log.warning("failed: %s", exc)
        log.error("failed", exc_info=True)
    return {"ok": True}


@app.post("/__probe/body")
async def _body(payload: dict):
    return {"ok": True}


@app.get("/__probe/ready")
async def _ready():
    return {"ok": True}
