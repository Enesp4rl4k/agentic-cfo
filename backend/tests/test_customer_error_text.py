"""No raw exception text reaches a customer screen: a plain Turkish sentence says what could not be done, the technical
text stays in the server log (with the job / organisation id).

Static half: in the files named below, an `except ... as exc` block may not put the exception into a field a screen later
reads (`detail=`, `message=`, `error=`, `last_error=`, `reason=`, `answer=`, a dict key `"error"`...). Our own sentences
that travel as exceptions are marked on the line: `# customer-text: ok <why>`.
Behavioural half: the same failures, driven with a canary in the exception text; the canary must not come out.
"""
from __future__ import annotations

import ast
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select

import app.database as database
from app.connectors.base import ConnectorAuthError, ConnectorConfigError
from app.models.agent_job import AgentJob, AgentJobStatus
from app.models.agent_run import AgentRun
from app.services.job_state import (
    SYNC_MESSAGES,
    WORKER_FAILED_MESSAGE,
    step_failed_message,
    sync_failure_kind,
    sync_failure_message,
)
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi, kullanici

CANARY = "CANARY-iban-TR330006100519786457841326-12345"
APP = Path(__file__).resolve().parents[1] / "app"
MARK = "# customer-text: ok"
FIELDS = {"detail", "message", "mesaj", "error", "error_message", "last_error", "reason", "answer", "cascade_error", "last_sync_error"}
CHECKED = (
    "agents/*_agent.py", "agents/*/*_agent.py", "agents/orchestration/*.py", "connectors/*.py", "api/ws_stream.py",
    "api/domain_analysis.py", "api/connectors.py", "api/agent_jobs.py", "agents/run_ledger.py",
    "services/scheduled_sync.py", "services/github_connector.py", "services/stripe_billing.py", "services/erp/*.py",
    "services/triggers/engine.py", "services/alert_dispatcher.py", "services/nl_simulation_bridge.py",
)


SAFE_CALLS = {"sync_failure_message", "step_failed_message", "exc_summary", "type"}


def _walk(node: ast.AST):
    """ast.walk that does not look inside the arguments of a call that turns an exception into a sentence or a class."""
    yield node
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in SAFE_CALLS:
        return
    for child in ast.iter_child_nodes(node):
        yield from _walk(child)


def _uses_exception_text(node: ast.AST, names: set[str]) -> bool:
    for sub in _walk(node):
        if isinstance(sub, ast.FormattedValue) and any(isinstance(n, ast.Name) and n.id in names for n in _walk(sub.value)):
            return True
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "str":
            if any(isinstance(a, ast.Name) and a.id in names for a in sub.args):
                return True
    return False


def _leaks(path: Path) -> list[str]:
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    found: list[str] = []
    for handler in (n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ExceptHandler) and n.name):
        names = {handler.name}
        for node in ast.walk(handler):
            hits: list[ast.AST] = []
            if isinstance(node, ast.keyword) and node.arg in FIELDS:
                hits.append(node.value)
            elif isinstance(node, ast.Dict):
                hits += [v for k, v in zip(node.keys, node.values, strict=False)
                         if isinstance(k, ast.Constant) and k.value in FIELDS]
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    key = t.attr if isinstance(t, ast.Attribute) else (t.slice.value if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) else None)
                    if key in FIELDS:
                        hits.append(node.value)
            for value in hits:
                line = value.lineno
                if _uses_exception_text(value, names) and MARK not in lines[line - 1]:
                    found.append(f"{path.relative_to(APP).as_posix()}:{line}: {lines[line - 1].strip()[:90]}")
    return found


def test_no_exception_text_goes_into_a_field_a_screen_reads() -> None:
    files = sorted({p for pattern in CHECKED for p in APP.glob(pattern)})
    assert len(files) > 60
    leaks = [leak for p in files for leak in _leaks(p)]
    assert not leaks, "exception text in a customer-facing field (log it, say a sentence):\n" + "\n".join(leaks)


# ── sentences by kind ─────────────────────────────────────────────────────────

def _status_error(code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("GET", f"https://upstream.example/x?token={CANARY}")
    return httpx.HTTPStatusError(CANARY, request=req, response=httpx.Response(code, request=req, text=CANARY))


@pytest.mark.parametrize(("exc", "kind"), [
    (ConnectorAuthError(CANARY), "auth"),
    (ConnectorConfigError(CANARY), "config"),
    (_status_error(401), "auth"),
    (_status_error(403), "auth"),
    (_status_error(429), "rate_limited"),
    (_status_error(503), "upstream"),
    (_status_error(404), "other"),
    (httpx.ConnectError(CANARY), "unreachable"),
    (httpx.ReadTimeout(CANARY), "unreachable"),
    (RuntimeError(CANARY), "other"),
])
def test_a_failed_pull_is_told_by_kind_never_by_its_text(exc: BaseException, kind: str) -> None:
    assert sync_failure_kind(exc) == kind
    said = sync_failure_message(exc)
    assert said == SYNC_MESSAGES[kind] and CANARY not in said and "upstream.example" not in said
    assert any(ch in said for ch in "çğıöşü")  # Turkish


def test_a_step_failure_names_the_missing_part_and_what_to_do() -> None:
    said = step_failed_message("Kâr-zarar")
    assert said.startswith("Kâr-zarar adımı tamamlanamadı") and "yeniden" in said and "adim_basarisiz" in said


# ── the same failures, end to end ─────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(monkeypatch):
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: c._maker)
        monkeypatch.setattr(database, "session_factory", lambda: c._maker)
        monkeypatch.setattr(database, "engine", lambda: None)
        yield c
        await arka_plan_bitsin()


async def test_a_crashing_agent_job_says_one_sentence_and_logs_the_rest(client, monkeypatch, caplog):
    from app.api import agent_jobs

    async def patladi(*a: Any) -> dict:
        raise RuntimeError(CANARY)

    monkeypatch.setattr(agent_jobs, "_dispatch_pipeline", patladi)
    _, org_id, _ = await kullanici(client, "hata-metni@example.com", role="owner")
    async with client._maker() as db:
        job = AgentJob(agent_type="cmo", org_id=org_id, status=AgentJobStatus.PENDING, input_data={})
        db.add(job)
        await db.commit()
        job_id = job.id
    with caplog.at_level(logging.ERROR):
        await agent_jobs._run_agent_pipeline(job_id, "cmo", {})

    async with client._maker() as db:
        row = await db.get(AgentJob, job_id)
        run = (await db.execute(select(AgentRun).where(AgentRun.job_id == job_id))).scalar_one()
    assert row.status == AgentJobStatus.FAILED
    assert row.error_message == WORKER_FAILED_MESSAGE and run.error == WORKER_FAILED_MESSAGE
    assert CANARY not in f"{row.error_message}{run.error}"
    assert org_id in caplog.text and "RuntimeError" in caplog.text  # the technical side is in the log, with the company


async def test_the_chat_socket_error_line_is_a_sentence() -> None:
    from app.api.ws_stream import _error_text

    said = _error_text(RuntimeError(f"provider said: {CANARY}"))
    assert CANARY not in said and "provider" not in said and "yeniden deneyin" in said


async def test_stripe_failures_return_sentences(monkeypatch) -> None:
    from types import SimpleNamespace

    from app.services.stripe_billing import StripeService

    svc = StripeService(SimpleNamespace(stripe_secret_key="", stripe_webhook_secret=""))

    class _Boom:
        def __getattr__(self, name: str) -> Any:
            raise RuntimeError(CANARY)

    svc._enabled = True
    svc._stripe = _Boom()
    out = [
        await svc.create_billing_portal_session(customer_id="cus_1", return_url="https://x.example"),
        await svc.cancel_subscription(subscription_id="sub_1", at_period_end=True),
    ]
    for result in out:
        assert result["error"] and CANARY not in result["error"], result
    assert out[1]["cancelled"] is False  # a failed cancellation never reads as a cancelled one


async def test_a_simulation_that_fails_says_nothing_was_calculated() -> None:
    from app.services.nl_simulation_bridge import SIMULATION_FAILED_MESSAGE

    assert "hesaplanmadı" in SIMULATION_FAILED_MESSAGE and CANARY not in SIMULATION_FAILED_MESSAGE


async def test_a_failing_cfo_step_leaves_a_sentence_on_the_job_not_the_exception(caplog) -> None:
    from app.agents.pnl_agent import run_pnl
    from app.agents.state import DEFAULT_RUN_CONFIG

    class _Row(dict):
        def get(self, *a: Any, **k: Any) -> Any:
            raise RuntimeError(CANARY)

        def __getitem__(self, key: Any) -> Any:
            raise RuntimeError(CANARY)

    with caplog.at_level(logging.ERROR):
        result = await run_pnl({"job_id": "job-canary", "transactions": [_Row(a=1)]}, DEFAULT_RUN_CONFIG)  # type: ignore[typeddict-item]
    assert result.ok is False
    assert result.detail == step_failed_message("Kâr-zarar") and CANARY not in result.detail
    assert "job-canary" in caplog.text

