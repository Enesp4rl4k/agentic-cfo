"""A failure is shown as a failure, in plain Turkish, and nothing is left waiting for ever.

- The queue refuses the job at upload time: the job is `failed` with a reason the status endpoint returns, and the
  upload is not counted (no job stays `pending` with nothing going to process it).
- A database outage is a 503 with Retry-After; a programming error stays a 500.
- No exception text reaches a person: the worker's failure sentence, the reaper's sentences and the handlers fixed
  here are fixed Turkish text (the cause goes to the log).
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import exc as sa_exc
from sqlalchemy import select, text

from app.config import get_settings
from app.models.analysis_job import AnalysisJob, JobStatus
from app.services.job_state import ENQUEUE_FAILED_MESSAGE
from tests.api_helpers import kullanici

P = "/api/v1"
CSV = b"Tarih;Aciklama;Tutar;Bakiye;Para Birimi\n01.11.2026;Satis;100,00;100,00;TRY\n"
_APP = Path(__file__).resolve().parent.parent / "app"


async def _used(client, org) -> int:
    async with client._maker() as db:
        return int((await db.execute(
            text("SELECT COALESCE(SUM(quantity),0) FROM usage_events WHERE org_id=:o AND resource='upload'"), {"o": org},
        )).scalar_one())


@pytest.fixture
def queue_down(monkeypatch):
    monkeypatch.setattr(get_settings(), "auto_enqueue_analysis_on_upload", True)

    async def refuse(job_id, budget_input=None):
        raise ConnectionError("Redis connection refused 10.0.0.5:6379")

    monkeypatch.setattr("app.worker.enqueue_analysis", refuse)


@pytest.mark.parametrize("route,field", [("/upload", "data"), ("/data-quality/validate-and-upload", "data")])
async def test_a_refused_enqueue_fails_the_job_in_turkish_and_gives_the_upload_back(client, queue_down, route, field):
    headers, org, _ = await kullanici(client, "kuyruk@example.com")
    r = await client.post(f"{P}{route}", headers=headers, files={"file": ("e.csv", CSV, "text/csv")})
    assert r.status_code in (200, 201), r.text
    data = r.json()["data"]
    assert data["dispatch"] == "failed"
    assert data["blocked_reason"] == ENQUEUE_FAILED_MESSAGE
    assert "Redis" not in r.text and "10.0.0.5" not in r.text

    async with client._maker() as db:
        job = (await db.execute(select(AnalysisJob))).scalar_one()
    assert job.status == JobStatus.FAILED and job.error_message == ENQUEUE_FAILED_MESSAGE

    status = (await client.get(f"{P}/analysis/{job.id}", headers=headers)).json()["data"]
    assert status["status"] == "failed" and status["error"] == ENQUEUE_FAILED_MESSAGE
    assert await _used(client, org) == 0  # counted, then given back


async def test_a_job_a_worker_already_claimed_is_not_failed_by_a_late_enqueue_error(client):
    from app.services.job_state import claim_for_analysis, fail_unqueued_job

    _, org, _ = await kullanici(client, "claimed@example.com")
    async with client._maker() as db:
        db.add(AnalysisJob(id="j1", org_id=org, status=JobStatus.PENDING, filename="f.csv", file_path="/x", file_type="csv"))
        await db.commit()
        assert await claim_for_analysis(db, "j1") is not None
        assert await fail_unqueued_job(db, "j1", org) is False
        assert (await db.get(AnalysisJob, "j1")).status == JobStatus.ANALYZING


# ── database outage ───────────────────────────────────────────────────────────

@pytest.fixture
async def db_client():
    from fastapi import APIRouter, Depends

    from app.database import get_db
    from app.main import app

    router = APIRouter()
    raised: dict[str, Exception] = {}

    @router.get("/__test/db")
    async def _probe(db=Depends(get_db)):
        await db.execute(text("select 1"))
        return {"ok": True}

    class _Broken:
        async def execute(self, *a, **k):
            raise raised["exc"]

    async def _broken_db():
        yield _Broken()

    app.include_router(router)
    app.dependency_overrides[get_db] = _broken_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            c.raised = raised  # type: ignore[attr-defined]
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != "/__test/db"]


def _op() -> Exception:
    return sa_exc.OperationalError("select 1", {}, Exception("connection refused"))


def _pool() -> Exception:
    return sa_exc.TimeoutError("QueuePool limit of size 5 overflow 10 reached")


def _iface_lost() -> Exception:
    e = sa_exc.InterfaceError("select 1", {}, Exception("connection is closed"))
    e.connection_invalidated = True
    return e


@pytest.mark.parametrize("make", [_op, _pool, _iface_lost])
async def test_a_database_outage_is_a_503_with_retry_after_in_turkish(db_client, make):
    db_client.raised["exc"] = make()
    r = await db_client.get("/__test/db")
    assert r.status_code == 503
    assert int(r.headers["retry-after"]) > 0
    body = r.json()
    assert body["error_code"] == "database_unavailable" and "tekrar deneyin" in body["error"]
    assert "select 1" not in r.text and "refused" not in r.text and "QueuePool" not in r.text


@pytest.mark.parametrize("exc", [
    sa_exc.ProgrammingError("select x", {}, Exception("syntax error")),
    sa_exc.InterfaceError("select 1", {}, Exception("another operation is in progress")),  # not invalidated: misuse
    sa_exc.IntegrityError("insert", {}, Exception("duplicate key")),
])
async def test_programming_errors_stay_a_500(db_client, exc):
    db_client.raised["exc"] = exc
    r = await db_client.get("/__test/db")
    assert r.status_code == 500 and "Retry-After" not in r.headers
    assert "syntax" not in r.text and "duplicate" not in r.text  # and the cause is still not shown


# ── no exception text to a person ─────────────────────────────────────────────

def _leaks(rel: str) -> list[str]:
    """Lines of a file that hand `str(exc)` / `{exc}` to a person: `error=str(exc)`, `"detail": str(exc)`, ..."""
    src = (_APP / rel).read_text(encoding="utf-8")
    out = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.keyword) and node.arg in ("error", "error_message") and "exc" in ast.dump(node.value):
            out.append(f"{rel}:{node.value.lineno} {node.arg}=...exc")
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values, strict=False):
                if isinstance(k, ast.Constant) and k.value in ("error", "detail") and "exc" in ast.dump(v):
                    out.append(f"{rel}:{v.lineno} {k.value}: ...exc")
    return out


@pytest.mark.parametrize("rel", ["worker.py", "api/bot_webhooks.py", "api/integrations_github.py", "services/job_reaper.py"])
def test_these_paths_do_not_hand_exception_text_to_a_person(rel):
    leaks = _leaks(rel)
    assert not leaks, "\n".join(leaks)


def test_the_anomaly_stream_does_not_yield_the_exception():
    src = (_APP / "api/anomalies.py").read_text(encoding="utf-8")
    assert "Analiz başlatılamadı: {exc}" not in src


def test_the_worker_failure_is_one_fixed_turkish_sentence_with_a_code():
    from app.services.job_state import WORKER_FAILED_CODE, WORKER_FAILED_MESSAGE

    src = (_APP / "worker.py").read_text(encoding="utf-8")
    assert "error=WORKER_FAILED_MESSAGE" in src and "publish_job_error(job_id, WORKER_FAILED_MESSAGE)" in src
    assert WORKER_FAILED_CODE in WORKER_FAILED_MESSAGE and re.search(r"[çğıöşü]", WORKER_FAILED_MESSAGE)


def test_the_reapers_sentences_are_turkish():
    from app.services import job_reaper as r

    for msg in (r.LEASE_EXPIRED_MESSAGE, r.NEVER_CLAIMED_MESSAGE.format(minutes=60), r.LEDGER_EXPIRED_MESSAGE):
        assert re.search(r"[çğıöşüÇĞİÖŞÜ]", msg) and not re.search(r"\b(the|worker|lease|expired)\b", msg, re.I)
    src = (_APP / "services/job_reaper.py").read_text(encoding="utf-8")
    assert "Analysis stopped" not in src and "lease expired" not in src
