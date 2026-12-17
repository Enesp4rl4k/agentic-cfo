"""Every process type of the product, started as its own process, fails on purpose with invented customer data in the
exception message; nothing it prints (stdout, stderr), writes to a log file or sends to Sentry (a fake transport that
appends to a file) may contain that data.

Entry points (see docs/ops/runbook.md, "Reading an error from the logs"):

  API                  `uvicorn app.main:app` (Dockerfile, compose, helm): real server, real startup, uvicorn's handlers
  worker               `arq app.worker.WorkerSettings`        (arq's logging config applied as its CLI does)
  maintenance worker   `arq app.worker.MaintenanceWorkerSettings`
  scheduler            APScheduler, inside the API and worker processes
  MCP server           `python -m app.mcp.server`
  PDF / sheet parser   `python -m app.services.pdf_isolation` and `sheet_child` (child processes of an upload)
  operator scripts     `python scripts/*.py` (import `app`), an uncaught exception, threads
  alembic              `alembic upgrade head`: `alembic/env.py` imports `app`, whose `__init__` installs the guard

What this cannot do: start `arq` itself (it needs a Redis) or the Postgres/asyncpg drivers; those are in the report.
"""
from __future__ import annotations

import ast
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
NAME = "Zorvexal " + "Kuark" + " Ltd"
IBAN = "DE" + "00" + "ZRVX" + "".join(str((i * 3 + 1) % 10) for i in range(14))
AMOUNT = "7" + ".654" + ".321" + ",98"
DESCRIPTION = "Kira bedeli " + "ZRVX-" + "5531"
CANARIES = {"name": NAME, "iban": IBAN, "amount": AMOUNT, "description": DESCRIPTION}
NEEDLES = [NAME.lower(), "zorvexal", IBAN.lower(), IBAN[:8].lower(), "7.654.321", "7654321", DESCRIPTION.lower(), "zrvx-5531"]


def _env(tmp_path: Path, **extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SENTRY", "PROBE"))}
    env.update(
        PYTHONUTF8="1", PYTHONPATH=str(BACKEND), USE_SQLITE="true", APP_ENV="test", LANGGRAPH_CHECKPOINT="memory",
        DATABASE_URL_OVERRIDE=f"sqlite+aiosqlite:///{(tmp_path / 'probe.db').as_posix()}",
        PROBE_CANARIES=json.dumps(CANARIES), PROBE_SENTRY_FILE=str(tmp_path / "sentry.jsonl"),
        SENTRY_DSN="https://key@o1.ingest.example.invalid/1", REDIS_URL="redis://127.0.0.1:1/0",
        TMP=str(tmp_path), TEMP=str(tmp_path), TMPDIR=str(tmp_path),
    )
    env.update(extra)
    return env


def _leaks(*texts: str) -> list[str]:
    joined = "\n".join(texts).lower()
    return [n for n in NEEDLES if n in joined]


def _stop(proc: subprocess.Popen[bytes]) -> None:
    """Only the process this test started. A venv's python on Windows is a launcher with the real interpreter as its
    child: take the tree by pid."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()


def _run(args: list[str], tmp_path: Path, *, stdin: str | None = None, timeout: int = 90, **env: str) -> tuple[int, str, str]:
    done = subprocess.run(
        [sys.executable, *args], cwd=BACKEND, env=_env(tmp_path, **env), input=stdin, capture_output=True,
        text=True, encoding="utf-8", timeout=timeout, check=False,
    )
    return done.returncode, done.stdout, done.stderr


def _sentry(tmp_path: Path) -> str:
    path = tmp_path / "sentry.jsonl"
    return path.read_text(encoding="utf-8") if path.exists() else ""


# ── API: the real uvicorn server ─────────────────────────────────────────────────────────────────────────────────

def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.parametrize("log_format", ["json", "plain"])
def test_api_under_uvicorn(tmp_path: Path, log_format: str) -> None:
    port = _free_port()
    out, err = (tmp_path / "out.txt").open("wb"), (tmp_path / "err.txt").open("wb")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "tests.support.log_probe_app:app", "--host", "127.0.0.1", "--port", str(port),
         "--log-level", "info"],
        cwd=BACKEND, env=_env(tmp_path, LOG_FORMAT=log_format), stdout=out, stderr=err,
    )
    base = f"http://127.0.0.1:{port}"
    responses: dict[str, tuple[int, str]] = {}
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"{base}/__probe/ready", timeout=2).read()
                break
            except (urllib.error.URLError, ConnectionError, OSError):
                assert proc.poll() is None, f"the server exited: {(tmp_path / 'err.txt').read_text(errors='replace')[-2000:]}"
                time.sleep(0.5)
        else:
            pytest.fail("the server never became ready")
        for path in ("unhandled", "database", "pydantic", "external", "background", "caught"):
            query = f"?iban={IBAN}&amount={AMOUNT}" if path == "unhandled" else ""
            try:
                with urllib.request.urlopen(urllib.request.Request(f"{base}/__probe/{path}{query}", headers={"X-Request-ID": f"req-{path}"}), timeout=15) as r:
                    responses[path] = (r.status, r.read().decode())
            except urllib.error.HTTPError as e:
                responses[path] = (e.code, e.read().decode())
        body = urllib.request.Request(f"{base}/__probe/body", data=json.dumps([NAME, IBAN, AMOUNT]).encode(),
                                      headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(body, timeout=15)
        except urllib.error.HTTPError as e:
            responses["body"] = (e.code, e.read().decode())
        time.sleep(1.5)
    finally:
        _stop(proc)
        out.close()
        err.close()
    stdout = (tmp_path / "out.txt").read_text(encoding="utf-8", errors="replace")
    stderr = (tmp_path / "err.txt").read_text(encoding="utf-8", errors="replace")
    sentry = _sentry(tmp_path)
    for name in ("unhandled", "database", "pydantic", "external"):
        assert responses[name][0] == 500, (name, responses[name])
        assert _leaks(responses[name][1]) == [], f"the 500 body of {name} carries the data"
        assert "request_id" in json.loads(responses[name][1])
    assert responses["body"][0] == 422
    console = stdout + stderr
    assert _leaks(console) == [], f"console ({log_format}) carries: {_leaks(console)}"
    assert _leaks(sentry) == [], f"sentry carries: {_leaks(sentry)}"
    # diagnosable: the class and our frame are there, and uvicorn's own traceback is the guarded one
    assert "ValueError" in console and "log_probe_app.py" in console
    assert "Exception in ASGI application" in console
    assert "statement-import" in console  # the background job's name
    assert sentry.strip(), "Sentry received nothing: the fake transport is not wired"
    if log_format == "json":
        lines = [json.loads(ln) for ln in console.splitlines() if ln.startswith("{")]
        ours = [ln for ln in lines if "CRITICAL UNHANDLED ERROR" in ln.get("msg", "") and "/__probe/unhandled" in ln["msg"]]
        assert ours and ours[0]["request_id"] == "req-unhandled", "the request id stays on the line"
    # the request path is logged by uvicorn's access log without its query string
    assert "iban=" not in console.lower()


# ── worker, maintenance worker, scheduler, scripts, threads ──────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", ["worker", "worker-maintenance"])
@pytest.mark.parametrize("log_format", ["json", "plain"])
def test_arq_workers(tmp_path: Path, mode: str, log_format: str) -> None:
    rc, out, err = _run(["-m", "tests.support.log_entrypoints_driver", mode], tmp_path, LOG_FORMAT=log_format)
    assert rc != 0, "the driver ends on an uncaught exception"
    assert _leaks(out, err, _sentry(tmp_path)) == [], f"{mode}/{log_format}: {_leaks(out, err, _sentry(tmp_path))}"
    assert "ValueError" in out + err and "log_entrypoints_driver.py" in out + err
    assert "job failed" in out + err and "Unhandled exception, process is exiting" in out + err


def test_control_the_same_failure_leaks_when_the_guard_is_switched_off(tmp_path: Path) -> None:
    """The searches in this file are not vacuous: without the guard the operator script prints the data."""
    code = (
        "import logging, runpy, sys\n"
        "import app\n"
        "from app.core import log_guard\n"
        "sys.excepthook = sys.__excepthook__\n"
        "logging.Handler.handle = log_guard._ORIGINAL_HANDLE\n"
        "logging.Formatter.formatException = log_guard._ORIGINAL_FORMAT_EXCEPTION\n"
        "sys.argv = ['driver', 'script']\n"
        "runpy.run_module('tests.support.log_entrypoints_driver', run_name='__main__')\n"
    )
    _rc, out, err = _run(["-c", code], tmp_path)
    assert _leaks(out, err), "the control must leak, or the tests above prove nothing"


def test_scheduler_job_failure(tmp_path: Path) -> None:
    _rc, out, err = _run(["-m", "tests.support.log_entrypoints_driver", "scheduler"], tmp_path)
    assert _leaks(out, err) == []
    assert "raised an exception" in out + err and "ValueError" in out + err, (out + err)[-1500:]


def test_operator_script_and_thread(tmp_path: Path) -> None:
    for mode in ("script", "thread"):
        rc, out, err = _run(["-m", "tests.support.log_entrypoints_driver", mode], tmp_path)
        assert _leaks(out, err) == [], mode
        assert "ValueError" in out + err and "log_entrypoints_driver.py" in out + err, (mode, out + err)
    assert rc == 0  # the thread's failure does not end the process; its report is the point


# ── MCP server ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_mcp_server_internal_failure(tmp_path: Path) -> None:
    code = (
        "import json, sys\n"
        "import app.mcp.server as s\n"
        "tool = s.TOOLS['mizan']\n"
        "def boom(api, args):\n"
        "    c = json.loads(__import__('os').environ['PROBE_CANARIES'])\n"
        "    raise ValueError('cannot read ' + repr(c['name'] + c['iban'] + c['amount']))\n"
        "object.__setattr__(tool, 'run', boom)\n"
        "s.main()\n"
    )
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": "mizan", "arguments": {"job_id": "3f2b8c1e-0000-4000-8000-000000000001"}}})
    rc, out, err = _run(["-c", code], tmp_path, stdin=request + "\n", CSUITE_API_KEY="k", CSUITE_BASE_URL="http://127.0.0.1:1")
    assert rc == 0, err[-1500:]
    assert _leaks(out, err) == [], "the MCP response or stderr carries the data"
    response = json.loads(out.strip().splitlines()[-1])
    assert response["error"]["message"] == "iç hata (ValueError)"
    assert "MCP tools/call failed" in err and "ValueError" in err


# ── parser children ──────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("module", ["app.services.pdf_isolation", "app.services.sheet_child"])
def test_parser_child_that_crashes(tmp_path: Path, module: str) -> None:
    """The child is started by an upload with the file's path and limits as arguments; a crash prints a traceback."""
    _rc, out, err = _run(["-m", module, str(tmp_path / "x.pdf"), "0", f"{NAME}{IBAN}", AMOUNT, DESCRIPTION, "5"], tmp_path)
    assert _leaks(out, err) == [], f"{module}: {_leaks(out, err)}"


# ── what makes the process types above covered ──────────────────────────────────────────────────────────────────

def test_every_entry_point_imports_the_app_package_so_the_guard_is_installed():
    """`app/__init__.py` installs the guard; a process that never imports `app` would not have it."""
    scripts = [BACKEND / "scripts" / "issue_pilot_invite.py", BACKEND / "scripts" / "reapply_erasures.py"]
    for path in scripts:
        names = {n.module or "" for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.ImportFrom)}
        names |= {a.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.Import) for a in n.names}
        assert any(x == "app" or x.startswith("app.") for x in names), f"{path.name} does not import app"
    env = (BACKEND / "alembic" / "env.py").read_text(encoding="utf-8")
    assert "from app." in env or "import app" in env, "alembic/env.py does not import app"
    init = (BACKEND / "app" / "__init__.py").read_text(encoding="utf-8")
    assert "log_guard" in init.split("clock")[0], "the guard must be installed before anything else"
