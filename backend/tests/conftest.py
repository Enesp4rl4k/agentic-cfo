"""
Session-wide test isolation.

Two independent hazards this file neutralises:

1. ``sys.modules`` stubbing.  Several agent test modules (``test_data_ingestion``,
   ``test_forecast_agent``, ``test_orchestrator_integration``,
   ``test_pipeline_integration``) inject *fake* ``langgraph`` / ``langchain_*``
   modules at import time so they can run in a lean environment.  Each guards
   with ``if mod not in sys.modules`` — but pytest's collection order means a
   stub-injecting module is sometimes imported before the real library is
   loaded, so the fake wins and every later test that needs the real
   ``StateGraph`` (notably ``test_cfo_pipeline`` / ``test_efatura_integration``)
   silently gets a no-op graph.  We pre-import the real libraries here (conftest
   loads before any test module) so those guards always skip, and we restore the
   real modules after every test as a backstop.

2. The database a test reaches without asking.  Code that takes an optional
   session (``app.services.company_context``) opens one of its own when none is
   passed, and that session follows ``DATABASE_URL_OVERRIDE`` — which, unset,
   is the developer's own ``aicfo_dev.db``.  A test run wrote a snapshot row
   into it before this was pinned to a throwaway file below.

3. Process-wide service singletons.  ~20 modules cache a singleton in a module
   global.  A fixture resets the ones that carry cross-test state.
"""
from __future__ import annotations

import os
import sys
import tempfile

import pytest

from app.core import clock as _clock

_clock.install()  # first: before langchain/pydantic and every app module bind `datetime` (section 1b)

# ── 0. Never the developer's database ────────────────────────────────────────
# Set before anything imports app.config, whose Settings is cached on first use.
if not os.environ.get("DATABASE_URL_OVERRIDE"):
    _TEST_DB = os.path.join(tempfile.gettempdir(), "aicfo_pytest.db")
    os.environ["DATABASE_URL_OVERRIDE"] = f"sqlite+aiosqlite:///{_TEST_DB}"
    os.environ.setdefault("USE_SQLITE", "true")

# The product's default is `invite_only`; the many tests that sign people up through /auth/register run in
# `open`, and the tests of the other modes set `registration_mode` on the settings explicitly.
os.environ.setdefault("REGISTRATION_MODE", "open")

# The product's default is `off` (no company data goes to a model); the many tests that exercise the model path run with
# masked egress, and the tests of the default itself read the Settings field, not the environment.
os.environ.setdefault("LLM_DATA_MODE", "masked")

# Hermetic checkpoints: get_checkpointer() now derives sqlite from USE_SQLITE,
# which would have every test writing ./langgraph_checkpoints.sqlite. Pin the
# in-memory backend here; the durability tests switch to sqlite explicitly.
os.environ.setdefault("LANGGRAPH_CHECKPOINT", "memory")

# ── 1. Pin the real langchain / langgraph modules ────────────────────────────
_REAL_MODULE_NAMES = (
    "langgraph",
    "langgraph.graph",
    "langgraph.constants",
    "langgraph.checkpoint",
    "langgraph.checkpoint.memory",
    "langchain_core",
    "langchain_core.messages",
    "langchain_core.runnables",
    "langchain_core.language_models",
    "langchain_core.language_models.chat_models",
    "langchain_openai",
)

_REAL_MODULES: dict[str, object] = {}
for _name in _REAL_MODULE_NAMES:
    try:
        _REAL_MODULES[_name] = __import__(_name, fromlist=["_"])
    except ImportError:  # pragma: no cover - lean env without the real package
        pass


# ── 1a. Cheap password hashing in tests ───────────────────────────────────────────
# app/services/auth.hash_password calls bcrypt.gensalt() with its default cost (12 rounds, ~0.2 s a hash, and the same
# again on every login check): most of the ~770 sign-up/login call sites in the suite paid it. A test that hashes
# asks for the library's minimum (4 rounds); the hash is still a real bcrypt hash that verify_password really checks
# (a wrong password still fails). Production code and its default are untouched; a caller that passes `rounds` keeps it.
import bcrypt as _bcrypt

_real_gensalt = _bcrypt.gensalt


def _cheap_gensalt(rounds: int = 4, prefix: bytes = b"2b") -> bytes:
    return _real_gensalt(rounds, prefix)


_bcrypt.gensalt = _cheap_gensalt

# ── 1b. One clock, pinned (app/core/clock.py) ───────────────────────────────────
# Every test starts at the same documented instant (`clock.TEST_INSTANT`, a Wednesday 10:00 UTC) and the clock
# ticks from there, so "today minus 3 days" is the same date on every run. `TEST_CLOCK_INSTANT` moves the whole
# session (the boundary-matrix job: 23:59:30, 21:00 UTC, month end, 29 Feb, ...). Installed before any app module
# is imported, so `datetime.now()` / `date.today()` in the product and in the tests read it. A test that truly
# needs the wall clock says so: `@pytest.mark.real_clock(reason="...")`. Guarded by tests/test_clock_guard.py.
SESSION_INSTANT = (
    _clock.parse_instant(os.environ["TEST_CLOCK_INSTANT"]) if os.environ.get("TEST_CLOCK_INSTANT") else _clock.TEST_INSTANT
)
# Collection (module-level "TODAY = date.today()") sees the instant itself, not a few seconds past it.
_clock.pin(SESSION_INSTANT, tick=False)


@pytest.fixture(autouse=True)
def _pinned_clock(request):
    marker = request.node.get_closest_marker("real_clock")
    if marker is not None:
        if not marker.kwargs.get("reason"):
            pytest.fail("@pytest.mark.real_clock needs reason=\"why this test must read the wall clock\"")
        _clock.unpin()
    else:
        _clock.pin(SESSION_INSTANT)
    yield
    _clock.pin(SESSION_INSTANT, tick=False)


@pytest.fixture(autouse=True)
def _restore_real_langchain_modules():
    """Undo any ``sys.modules`` stubbing a test (or its import) left behind."""
    yield
    for name, mod in _REAL_MODULES.items():
        if sys.modules.get(name) is not mod:
            sys.modules[name] = mod


# ── 1c. The erasure tombstone on every write, as in the API and the workers ──────
# app/services/privacy/write_guard.py: installed by app.main and app.worker at import; a test that never imports
# either must run under the same session hooks.
from app.services.privacy import write_guard as _write_guard

_write_guard.install()


# ── 2. Reset stateful service singletons between tests ───────────────────────
def _reset_singletons() -> None:
    resets: list[tuple[str, str]] = [
        ("app.agents.checkpointer", "_CHECKPOINTER"),
        ("app.core.redis_client", "_client"),
        ("app.services.llm_router", "_router_instance"),
        ("app.services.cache_service", "_cache_service_instance"),
        ("app.services.agent_bus", "_bus_instance"),
        ("app.services.agent_memory", "_default_store"),
        ("app.services.company_context", "_ctx_service"),
        ("app.services.conversation_memory", "_conversation_svc"),
        ("app.services.conversation_memory", "_memory_injector"),
        ("app.services.cascade_simulator", "_default_simulator_instance"),
        ("app.services.reasoning_loop", "_reasoning_loop"),
    ]
    for mod_name, attr in resets:
        mod = sys.modules.get(mod_name)
        if mod is not None and hasattr(mod, attr):
            setattr(mod, attr, None)

    gw = sys.modules.get("app.platform.model_gateway")
    if gw is not None and hasattr(gw, "reset_ledger"):
        gw.reset_ledger()

    # In-process rate-limit buckets leak across tests → spurious 429s.
    rl = sys.modules.get("app.middleware.rate_limit")
    if rl is not None and hasattr(rl, "_counters"):
        rl._counters.clear()


@pytest.fixture(autouse=True)
def _isolate_service_singletons():
    _reset_singletons()
    yield
    _reset_singletons()


# ── 2b. No test reaches a real webhook ───────────────────────────────────────
# AlertDispatcher reports "delivered" only when an HTTP endpoint answered. Tests
# inject a transport that answers 200 for every URL (the test-only seam); a test
# that wants a failure or a recording transport overrides it with monkeypatch.
@pytest.fixture(autouse=True)
def _alert_dispatcher_answers_200(monkeypatch):
    import httpx

    from app.services.alert_dispatcher import AlertDispatcher

    monkeypatch.setattr(
        AlertDispatcher, "transport", httpx.MockTransport(lambda request: httpx.Response(200))
    )

# ── 2b-i. No test reaches DNS or a user-supplied URL ─────────────────────────
# app/core/outbound resolves a destination before it connects. Names resolve to a fixed public
# address here (an IP literal is itself); a test of the guard installs its own resolver.
@pytest.fixture(autouse=True)
def _outbound_resolves_without_dns():
    from app.core import outbound

    async def resolve(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    outbound.set_test_seams(resolve, None)
    yield
    outbound.set_test_seams(None, None)

# ── 2c. A request does not start a background delivery ───────────────────────
# `outbox.kick()` spawns a delivery on its own session after an invitation or a reset is
# written. A test drives the outbox itself (`deliver_pending`), on its own database.
@pytest.fixture(autouse=True)
def _outbox_does_not_kick(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "outbox_kick_on_enqueue", False)


# ── 2d. Verification is off unless a test is about it ─────────────────────────
# A new account must verify its address before it can sign in. Most tests register and sign in at
# once, so they run with it off; tests of verification turn it on (`email_verification_required`).
@pytest.fixture(autouse=True)
def _email_verification_off_by_default(monkeypatch, request):
    from app.config import get_settings

    if request.node.get_closest_marker("email_verification"):
        return
    monkeypatch.setattr(get_settings(), "email_verification_required", False)


# ── 3. Shared HTTP client fixture ────────────────────────────────────────────
# An in-memory FastAPI app with its own throwaway database, yielded per test.
# Lives here (not in test_ingest) so every API test file can request `client`
# without importing it — importing a fixture from another module shadows it in
# the importer (ruff F811) and hides that it is a fixture at all.
import pytest_asyncio


@pytest_asyncio.fixture
async def client(tmp_path, monkeypatch):
    from app.config import get_settings
    from tests.api_helpers import bellek_istemcisi

    settings = get_settings()
    monkeypatch.setattr(settings, "storage_local_path", str(tmp_path))
    monkeypatch.setattr(settings, "auto_enqueue_analysis_on_upload", False)
    async with bellek_istemcisi() as c:
        yield c


# ── 3b. Runs without an organisation ──────────────────────────────────────────
# Most pipeline tests run with no organisation, so there is no base currency to
# assume for a file that states none (and the rule is: unknown currency is held).
# They are about other things; they get TRY. A run WITH an org_id reads the real
# lookup, so the currency rule itself is tested against it.
@pytest.fixture(autouse=True)
def _base_currency_for_orgless_runs(monkeypatch, request):
    # The currency-rule tests opt out (`pytestmark = pytest.mark.real_currency`).
    if request.node.get_closest_marker("real_currency"):
        return
    import app.services.org_identity as org_identity

    real = org_identity.own_base_currency

    async def lookup(org_id):
        return (await real(org_id) or "TRY") if org_id else "TRY"

    monkeypatch.setattr(org_identity, "own_base_currency", lookup)


# ── 4. The order a failing run used ──────────────────────────────────────────
# verify runs pytest with --no-header, which hides pytest-randomly's seed; an
# order-dependent failure is then one nobody can replay.
def pytest_terminal_summary(terminalreporter, exitstatus, config):
    seed = getattr(config.option, "randomly_seed", None)
    if isinstance(seed, int):
        terminalreporter.write_line(f"Test order: -p randomly --randomly-seed={seed}")
