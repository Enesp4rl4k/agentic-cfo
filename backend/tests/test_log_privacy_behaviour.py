"""No log record leaves the process with an exception's message: pushed through real failure paths and every sink.

Invented counterparty, IBAN, amount and description are put INTO the exception messages (as a parser, SQLAlchemy and
pydantic do with the row that failed), the failure is taken through a real code path, and afterwards the text of every
sink is searched for the invented values:

  console (plain format + the redaction filter, as `LOG_FORMAT=plain`), JSON lines (`JSONFormatter`, as production),
  a log file, uvicorn's own handlers (its `LOGGING_CONFIG`), arq's own handlers (`arq.logs.default_log_config`),
  pytest's capture handler, and Sentry (the real `init_sentry` with a fake transport: events, breadcrumbs, transactions).

The first test proves the harness can see a leak: with the guard switched off the same failure shows the values.
The values are built at run time; no real-looking name or IBAN sits in the tree. Entry points that are separate
processes (uvicorn, worker, MCP server, operator scripts, parser children) are in test_log_privacy_entrypoints.py.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import logging.config
import sys
import threading
import traceback
import types
import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
import sentry_sdk
from pydantic import BaseModel
from sentry_sdk.transport import Transport

from app.core import log_guard
from app.core.log_redaction import RedactingFilter
from app.services.telemetry import JSONFormatter
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi, kullanici

NAME = "Zorvexal " + "Kuark" + " Ltd"
# Not a TR IBAN: `redact` masks those by shape, which would hide a leak this test must see.
IBAN = "DE" + "00" + "ZRVX" + "".join(str((i * 3 + 1) % 10) for i in range(14))
AMOUNT = "7" + ".654" + ".321" + ",98"
DESCRIPTION = "Kira bedeli " + "ZRVX-" + "5531"
ROW = f"{NAME} | {IBAN} | {AMOUNT} | {DESCRIPTION}"
NEEDLES = {
    "name": NAME.lower(), "word": "zorvexal", "iban": IBAN.lower(), "iban_head": IBAN[:8].lower(),
    "amount": "7.654.321", "amount_digits": "7654321", "description": DESCRIPTION.lower(), "ref": "zrvx-5531",
}
_STD = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}


class _Transport(Transport):
    """Every Sentry envelope item, serialised, in `ITEMS`: nothing is sent."""

    ITEMS: list[str] = []

    def capture_envelope(self, envelope: Any) -> None:
        for item in envelope.items:
            _Transport.ITEMS.append(json.dumps(item.payload.json, default=str, ensure_ascii=False))


class Sinks:
    def __init__(self, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
        self.console, self.json, self.uvicorn, self.arq = io.StringIO(), io.StringIO(), io.StringIO(), io.StringIO()
        self.file_path = tmp_path / "app.log"
        self.caplog = caplog

    def texts(self) -> dict[str, str]:
        for h in logging.getLogger().handlers:
            h.flush()
        records = []
        for r in self.caplog.records:
            parts = [r.getMessage(), r.name]
            if r.exc_info:
                parts.append(logging.Formatter().formatException(r.exc_info))
            parts.append(str(r.exc_text or ""))
            parts.extend(f"{k}={v!r}" for k, v in r.__dict__.items() if k not in _STD and not k.startswith("_"))
            records.append("\n".join(parts))
        return {
            "console": self.console.getvalue(),
            "json lines": self.json.getvalue(),
            "log file": self.file_path.read_text(encoding="utf-8") if self.file_path.exists() else "",
            "uvicorn handlers": self.uvicorn.getvalue(),
            "arq handlers": self.arq.getvalue(),
            "pytest capture": "\n".join(records),
            "sentry": "\n".join(_Transport.ITEMS),
        }

    def leaks(self) -> list[str]:
        found = []
        for sink, text in self.texts().items():
            low = text.lower()
            found += [f"{needle} in {sink}" for needle, value in NEEDLES.items() if value in low]
        return found


@pytest.fixture
def sinks(tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> Iterator[Sinks]:
    s = Sinks(tmp_path, caplog)
    root = logging.getLogger()
    touched = ["uvicorn", "uvicorn.error", "uvicorn.access", "arq", "arq.worker", "arq.jobs"]
    saved = {n: (logging.getLogger(n).handlers[:], logging.getLogger(n).propagate, logging.getLogger(n).level) for n in touched}
    root_handlers, root_level = root.handlers[:], root.level
    caplog.set_level(logging.DEBUG)

    console = logging.StreamHandler(s.console)
    console.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    console.addFilter(RedactingFilter())
    jsonh = logging.StreamHandler(s.json)
    jsonh.setFormatter(JSONFormatter())
    fileh = logging.FileHandler(s.file_path, encoding="utf-8")
    fileh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    for h in (console, jsonh, fileh):
        root.addHandler(h)
    root.setLevel(logging.DEBUG)

    from arq.logs import default_log_config
    from uvicorn.config import LOGGING_CONFIG

    logging.config.dictConfig(json.loads(json.dumps(LOGGING_CONFIG)))
    logging.config.dictConfig(default_log_config(False))
    for name, stream in (("uvicorn", s.uvicorn), ("arq", s.arq)):
        for h in logging.getLogger(name).handlers:
            if isinstance(h, logging.StreamHandler):
                h.setStream(stream)
    for h in logging.getLogger("uvicorn.access").handlers:
        if isinstance(h, logging.StreamHandler):
            h.setStream(s.uvicorn)

    _Transport.ITEMS = []
    for scope in (sentry_sdk.get_global_scope(), sentry_sdk.get_isolation_scope(), sentry_sdk.get_current_scope()):
        scope.clear()  # breadcrumbs of an earlier test (the control test runs with the guard off) live on the scope
    real_init = sentry_sdk.init
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: real_init(**{**kw, "transport": _Transport}))
    from app.services.sentry_monitoring import init_sentry

    assert init_sentry(types.SimpleNamespace(
        sentry_dsn="https://key@o1.ingest.example.invalid/1", sentry_environment="test",
        sentry_traces_sample_rate="1.0", app_version="test"))
    try:
        yield s
    finally:
        sentry_sdk.init()  # disabled again
        for scope in (sentry_sdk.get_global_scope(), sentry_sdk.get_isolation_scope(), sentry_sdk.get_current_scope()):
            scope.clear()
        for h in (console, jsonh, fileh):
            root.removeHandler(h)
            h.close()
        root.handlers[:] = root_handlers
        root.setLevel(root_level)
        for n, (handlers, propagate, level) in saved.items():
            lg = logging.getLogger(n)
            lg.handlers[:], lg.propagate = handlers, propagate
            lg.setLevel(level)


log = logging.getLogger("tests.log_privacy")


def capture(exc: BaseException) -> None:
    """What the Sentry integrations do for an unhandled exception that never goes through logging."""
    sentry_sdk.capture_exception(exc)


# ── the failures: each puts the invented row into the message, as the real library would ─────────────────────────

def parser_error() -> ValueError:
    try:
        raise ValueError(f"cannot read {ROW!r}")
    except ValueError as exc:
        return exc


def db_constraint_error() -> BaseException:
    import sqlalchemy as sa
    from sqlalchemy.exc import IntegrityError

    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("create table t (slug text unique, note text)"))
        conn.execute(sa.text("insert into t values (:s, :n)"), {"s": NAME, "n": DESCRIPTION})
        try:
            conn.execute(sa.text("insert into t values (:s, :n)"), {"s": NAME, "n": f"{IBAN} {AMOUNT}"})
        except IntegrityError as exc:
            assert NAME in str(exc), "the fixture must produce the message the guard exists for"
            return exc
    raise AssertionError("no constraint error")


class _Row(BaseModel):
    amount: float
    note: str


def pydantic_error() -> BaseException:
    from pydantic import ValidationError

    try:
        _Row.model_validate({"amount": f"{AMOUNT} {NAME}", "note": ROW})
    except ValidationError as exc:
        assert NAME in str(exc)
        return exc
    raise AssertionError("no validation error")


def http_status_error() -> BaseException:
    transport = httpx.MockTransport(lambda request: httpx.Response(422, json={"detail": ROW}))
    with httpx.Client(transport=transport) as client:
        try:
            client.get(f"https://erp.example.invalid/v1/rows?iban={IBAN}&amount={AMOUNT}").raise_for_status()
        except httpx.HTTPStatusError as exc:
            assert IBAN in str(exc)
            return exc
    raise AssertionError("no status error")


def third_party_error() -> BaseException:
    try:
        raise httpx.ConnectError(f"tls failed for {ROW}")
    except httpx.ConnectError as exc:
        return exc


def chained_error() -> BaseException:
    try:
        try:
            raise KeyError(NAME)
        except KeyError as inner:
            raise RuntimeError(f"row {AMOUNT} failed") from inner
    except RuntimeError:
        try:
            raise ValueError(DESCRIPTION)  # implicit context: the RuntimeError, whose cause is the KeyError
        except ValueError as outer:
            return outer


def group_error() -> BaseException:
    try:
        raise ExceptionGroup(f"batch {NAME}", [ValueError(ROW), KeyError(IBAN), OSError(AMOUNT)])
    except ExceptionGroup as exc:
        return exc


FAILURES = {
    "parser": parser_error,
    "database": db_constraint_error,
    "pydantic": pydantic_error,
    "external http": http_status_error,
    "third party": third_party_error,
    "chained": chained_error,
    "exception group": group_error,
}


def _log_each_way(exc: BaseException) -> None:
    """The ways the 113+ call sites hand an exception to logging."""
    try:
        raise exc
    except BaseException as caught:
        log.exception("failed (exception)")
        log.error("failed (exc_info=True)", exc_info=True)
        log.warning("failed (%%s of the exception): %s", caught)
        log.warning("failed (%%r of the exception): %r", caught)
        log.error("failed (exc_info=exc)", exc_info=caught)
        log.error("failed (tuple)", exc_info=(type(caught), caught, caught.__traceback__))
        log.error(caught)  # type: ignore[arg-type]
        logging.getLogger("uvicorn.error").error("Exception in ASGI application\n", exc_info=caught)
        logging.getLogger("arq.worker").exception("%6.2fs ! %s failed, %s: %s", 0.1, "job:abc", type(caught).__name__, caught)
        logging.getLogger("app.worker").error("rendered: %s", "".join(traceback.format_exception(caught)))
        capture(caught)
        logging.getLogger("child").info("%(who)s", {"who": caught})
        log.warning("with extra", extra={"error": caught})
        log.warning("query line: %s %s", "GET", httpx.URL(f"https://erp.example.invalid/v1/rows?iban={IBAN}&amount={AMOUNT}"))
        logging.getLogger("uvicorn.access").info(
            '%s - "%s %s HTTP/%s" %d', "127.0.0.1:1", "GET", f"/api/v1/ledger?counterparty={NAME}&amount={AMOUNT}", "1.1", 200)


@pytest.mark.parametrize("kind", list(FAILURES))
def test_no_sink_carries_the_row_whatever_the_call_site_does(sinks: Sinks, kind: str):
    _log_each_way(FAILURES[kind]())
    assert sinks.leaks() == []
    texts = sinks.texts()
    # non-vacuous, and still diagnosable: the class and the place of the failure are there
    for sink in ("console", "json lines", "log file", "uvicorn handlers", "arq handlers"):
        assert "test_log_privacy_behaviour.py" in texts[sink], f"{kind}: no frame location in {sink}"
    expected = type(FAILURES[kind]()).__name__
    assert expected in texts["console"] and expected in texts["json lines"]
    assert texts["sentry"] and expected in texts["sentry"], "Sentry saw nothing (fake transport not wired)"


def test_the_harness_sees_a_leak_when_the_guard_is_off(sinks: Sinks, monkeypatch: pytest.MonkeyPatch):
    """Without the guard the same failures put the row in every sink: the searches above are not vacuous."""
    monkeypatch.setattr(logging.Handler, "handle", log_guard._ORIGINAL_HANDLE)
    monkeypatch.setattr(logging.Formatter, "formatException", log_guard._ORIGINAL_FORMAT_EXCEPTION)
    log.exception("failed")
    try:
        raise parser_error()
    except ValueError as exc:
        log.exception("failed")
        log.warning("failed %s", exc)
    leaking = {entry.split(" in ", 1)[1] for entry in sinks.leaks()}
    assert {"console", "json lines", "log file", "pytest capture"} <= leaking


def test_the_traceback_keeps_class_chain_and_frames(sinks: Sinks):
    try:
        raise chained_error()
    except ValueError:
        log.exception("failed")
    out = sinks.console.getvalue()
    assert "ValueError" in out and "RuntimeError" in out and "KeyError" in out
    assert "The above exception was the direct cause" in out and "During handling of the above exception" in out
    assert "chained_error" in out  # a frame of our own code
    assert sinks.leaks() == []


def test_a_message_on_the_allowlist_is_kept_and_a_lookalike_with_a_parameter_is_not(sinks: Sinks):
    from sqlalchemy.exc import OperationalError

    try:
        raise ConnectionRefusedError(111, "Connect call failed ('127.0.0.1', 5432)")
    except ConnectionRefusedError:
        log.exception("db down")
    assert "ConnectionRefusedError: [Errno 111] Connect call failed ('127.0.0.1', 5432)" in sinks.console.getvalue()

    connect_phase = OperationalError(None, None, ConnectionRefusedError("[Errno 111] Connect call failed ('10.0.0.5', 5432)"))
    with_statement = OperationalError("insert into t values (?, ?)", (NAME, IBAN), Exception("locked"))
    for err in (connect_phase, with_statement):
        try:
            raise err
        except OperationalError:
            log.exception("db failed")
    assert sinks.leaks() == []
    assert "insert into t" not in sinks.console.getvalue()


def test_a_traceback_rendered_to_text_before_logging_loses_its_messages(sinks: Sinks):
    """Starlette gives uvicorn `traceback.format_exc()` as the lifespan failure message."""
    try:
        raise parser_error()
    except ValueError:
        text = traceback.format_exc()
    assert NAME in text
    logging.getLogger("uvicorn.error").error(text)
    logging.getLogger("uvicorn.error").error("Application startup failed. Exiting.\n%s", text)
    assert sinks.leaks() == []
    assert "ValueError: [message withheld]" in sinks.uvicorn.getvalue()


def test_warnings_carry_category_and_place_never_the_text(sinks: Sinks):
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.showwarning = log_guard._showwarning  # catch_warnings restores it
        warnings.warn_explicit(f"could not parse {ROW}", UserWarning, filename="site-packages/pandas/io/x.py", lineno=7)
    assert sinks.leaks() == []
    assert "UserWarning at x.py:7" in sinks.console.getvalue()


def test_an_uncaught_exception_in_a_thread_or_the_main_hook_is_logged_without_its_message(sinks: Sinks):
    def boom() -> None:
        raise parser_error()

    try:
        boom()
    except ValueError as exc:
        # pytest swaps `threading.excepthook` for the length of a test: call the guard's hook as the interpreter would
        log_guard._thread_excepthook(threading.ExceptHookArgs((ValueError, exc, exc.__traceback__, threading.current_thread())))
    try:
        raise parser_error()
    except ValueError:
        sys.excepthook(*sys.exc_info())  # type: ignore[arg-type]
    assert sinks.leaks() == []
    out = sinks.console.getvalue()
    assert "Unhandled exception in thread" in out and "Unhandled exception, process is exiting" in out


# ── real code paths ───────────────────────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def app_env(monkeypatch: pytest.MonkeyPatch):
    from app import database

    async with bellek_istemcisi() as client:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: client._maker)
        monkeypatch.setattr(database, "session_factory", lambda: client._maker)
        monkeypatch.setattr(database, "engine", lambda: None)
        yield client
        await arka_plan_bitsin()


async def test_a_background_job_that_fails_with_the_row_in_its_message(sinks: Sinks, app_env):
    from app.core.background import spawn

    async def work() -> None:
        raise parser_error()

    spawn(work(), name="statement-import")
    await asyncio.sleep(0.05)
    await arka_plan_bitsin()
    assert sinks.leaks() == []
    assert "Background task statement-import failed" in sinks.console.getvalue()
    assert "ValueError" in sinks.json.getvalue()


async def test_the_worker_when_the_pipeline_fails_with_the_row_in_its_message(sinks: Sinks, app_env, monkeypatch, tmp_path):
    from app.models.analysis_job import AnalysisJob, JobStatus
    from app.worker import run_cfo_analysis

    async def failing_pipeline(*_a: Any, **_k: Any) -> Any:
        raise parser_error()

    monkeypatch.setattr("app.agents.orchestrator.run_cfo_pipeline", failing_pipeline)
    _headers, org_id, _uid = await kullanici(app_env, f"{uuid4().hex[:10]}@x.com")
    f = tmp_path / "ekstre.csv"
    f.write_text("Tarih;Aciklama;Tutar\n05.01.2026;Kira;100,00\n", encoding="utf-8")
    async with app_env._maker() as db:
        job = AnalysisJob(filename="ekstre.csv", file_path=str(f), file_type="csv", org_id=org_id, status=JobStatus.PENDING)
        db.add(job)
        await db.commit()
        job_id = job.id
    try:
        await run_cfo_analysis({}, job_id)
    except Exception:  # a transient failure is re-raised for arq to retry
        pass
    async with app_env._maker() as db:
        stored = await db.get(AnalysisJob, job_id)
        stored_text = f"{stored.error_message} {json.dumps(stored.result_metadata, default=str)}"
    assert sinks.leaks() == []
    assert NAME not in stored_text and IBAN not in stored_text
    assert "ARQ worker: job=" in sinks.console.getvalue() and "failed" in sinks.console.getvalue()


async def test_the_agent_node_that_catches_and_logs_the_exception(sinks: Sinks, monkeypatch):
    from app.agents import pnl_agent

    def failing(*_a: Any, **_k: Any) -> Any:
        raise parser_error()

    monkeypatch.setattr(pnl_agent, "_compute_pnl", failing)
    state = {"transactions": [{"amount": 1}], "job_id": "job-1"}
    await pnl_agent.run_pnl(state, types.SimpleNamespace())  # type: ignore[arg-type]
    assert sinks.leaks() == []
    assert "P&L agent failed for job=job-1" in sinks.console.getvalue()


async def test_an_unhandled_500_and_a_422_through_the_real_app(sinks: Sinks, app_env):
    from fastapi import APIRouter

    from app.main import app

    router = APIRouter()

    @router.get("/__probe/unhandled")
    async def unhandled_route() -> None:
        raise parser_error()

    @router.get("/__probe/database")
    async def database() -> None:
        raise db_constraint_error()

    @router.post("/__probe/body")
    async def body(row: _Row) -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(router)
    try:
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r500 = await client.get("/__probe/unhandled", headers={"X-Request-ID": "req-probe-500"})
            rdb = await client.get("/__probe/database")
            r422 = await client.post("/__probe/body", json={"amount": f"{AMOUNT} {NAME}", "note": ROW})
    finally:
        app.router.routes[:] = [r for r in app.router.routes if not getattr(r, "path", "").startswith("/__probe")]
    assert r500.status_code == 500 and rdb.status_code == 500 and r422.status_code == 422
    # the 500 body is a fixed sentence plus the request id: nothing of the exception
    for response in (r500, rdb):
        assert response.json()["data"] is None and "request_id" in response.json()
        assert not any(v.lower() in response.text.lower() for v in NEEDLES.values())
    assert sinks.leaks() == []
    lines = [json.loads(line) for line in sinks.json.getvalue().splitlines() if line.startswith("{")]
    unhandled = [ln for ln in lines if "CRITICAL UNHANDLED ERROR" in ln["msg"] and "/__probe/unhandled" in ln["msg"]]
    assert unhandled and unhandled[0].get("request_id"), "the request id must stay on the line"
    assert "ValueError at" in unhandled[0]["msg"]


async def test_the_run_row_stores_one_sentence_and_the_log_the_class_and_place_not_the_message(sinks: Sinks, app_env):
    from sqlalchemy import select

    from app.agents.run_ledger import agent_run
    from app.models.agent_run import AgentRun

    _headers, org_id, _uid = await kullanici(app_env, f"{uuid4().hex[:10]}@x.com")
    async with app_env._maker() as db:
        with pytest.raises(ValueError):
            async with agent_run(db, pipeline="cfo", org_id=org_id, job_id="job-x"):
                raise parser_error()
    async with app_env._maker() as db:
        rows = (await db.execute(select(AgentRun))).scalars().all()
    assert rows and all(NAME not in (r.error or "") and AMOUNT not in (r.error or "") for r in rows)
    # the run list is a customer screen: one sentence there; the class and the place are in the log
    from app.services.job_state import WORKER_FAILED_MESSAGE

    assert all(r.error == WORKER_FAILED_MESSAGE for r in rows)
    assert "ValueError at" in sinks.console.getvalue() and sinks.leaks() == []


async def test_a_scheduler_job_that_fails_with_the_row_in_its_message(sinks: Sinks, monkeypatch):
    from app import scheduler

    async def failing() -> None:
        raise parser_error()

    monkeypatch.setattr("app.services.job_reaper.reap_and_notify", failing)
    await scheduler._run_stuck_job_reaper()
    assert sinks.leaks() == []
    assert "Stuck-job reaper run error: ValueError at" in sinks.console.getvalue()


@pytest.mark.parametrize(
    ("type_name", "message", "kept"),
    [
        ("builtins.ConnectionRefusedError", "[Errno 111] Connect call failed ('10.0.0.5', 5432)", True),
        ("builtins.ConnectionRefusedError", f"[Errno 111] Connect call failed ('{NAME}', 5432)", False),
        ("socket.gaierror", "[Errno -2] Name or service not known", True),
        ("socket.gaierror", f"[Errno -2] Name or service not known: {NAME}", False),
        ("redis.exceptions.ConnectionError", "Error 111 connecting to redis:6379. Connection refused.", True),
        ("redis.exceptions.ConnectionError", f"Error 111 connecting to redis:6379. {ROW}", False),
        ("asyncpg.exceptions.InvalidPasswordError", 'password authentication failed for user "aicfo_app"', True),
        ("httpx.HTTPStatusError", "Client error '404 Not Found' for url 'https://erp.example.invalid/v1/rows/12'", True),
        ("httpx.HTTPStatusError", f"Client error '404 Not Found' for url 'https://erp.example.invalid/v1/rows?iban={IBAN}'", False),
        ("sqlalchemy.exc.OperationalError", "(asyncpg.exceptions.CannotConnectNowError) the database system is starting up", True),
        ("sqlalchemy.exc.OperationalError", f"(sqlite3.IntegrityError) UNIQUE failed\n[SQL: insert into t values (?)]\n[parameters: ('{NAME}',)]", False),
        ("builtins.ValueError", "cannot read 5", False),
        ("builtins.KeyError", NAME, False),
    ],
)
def test_the_allowlist_keeps_only_whole_matches_for_the_named_class(type_name: str, message: str, kept: bool):
    assert (log_guard.allowed_message(type_name, message) == message) is kept


def test_a_message_cached_in_exc_text_before_the_guard_ran_is_not_reused(sinks: Sinks):
    exc = parser_error()
    record = logging.LogRecord("early", logging.ERROR, __file__, 1, "failed", (), (type(exc), exc, exc.__traceback__))
    record.exc_text = f"ValueError: {ROW}"  # a formatter that ran before the guard cached this
    logging.getLogger("early").handle(record)
    assert sinks.leaks() == []
    assert "ValueError" in sinks.console.getvalue()


def test_a_handler_added_after_startup_and_a_record_from_a_child_logger_are_covered(sinks: Sinks):
    late = io.StringIO()
    handler = logging.StreamHandler(late)
    handler.setFormatter(logging.Formatter("%(name)s %(message)s"))
    parent = logging.getLogger("vendor")
    parent.addHandler(handler)
    try:
        try:
            raise parser_error()
        except ValueError as exc:
            logging.getLogger("vendor.deep.client").exception("call failed: %s", exc)
    finally:
        parent.removeHandler(handler)
    assert [n for n in NEEDLES.values() if n in late.getvalue().lower()] == []
    assert "ValueError" in late.getvalue()
