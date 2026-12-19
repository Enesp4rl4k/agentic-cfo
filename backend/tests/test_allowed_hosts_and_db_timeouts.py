"""Host allow-list (TrustedHostMiddleware) and Postgres statement/lock timeouts (readiness 1.9 and 3.4)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import database
from app.config import Settings
from app.core.preflight import check_settings
from tests.test_preflight import CLEAN_ENV, NO_MAIL_NEEDED, production_settings

REPO = Path(__file__).resolve().parents[2]


def test_allowed_hosts_is_a_comma_separated_list_and_empty_means_off() -> None:
    assert Settings(_env_file=None, allowed_hosts="").allowed_host_list == []
    assert Settings(_env_file=None, allowed_hosts=" api.x.test, localhost ,,").allowed_host_list == ["api.x.test", "localhost"]


def test_the_test_app_has_no_host_middleware_so_nothing_changes_for_tests() -> None:
    from app.main import app

    assert not any(m.cls is TrustedHostMiddleware for m in app.user_middleware)


def test_the_middleware_answers_listed_hosts_and_refuses_others() -> None:
    app = FastAPI()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=Settings(_env_file=None, allowed_hosts="api.x.test,localhost,127.0.0.1").allowed_host_list)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for host in ("api.x.test", "localhost", "127.0.0.1"):
        assert TestClient(app, base_url=f"http://{host}").get("/health").status_code == 200
    assert TestClient(app, base_url="http://evil.test").get("/health").status_code == 400


def test_production_without_allowed_hosts_is_fatal_and_development_only_warns() -> None:
    findings = check_settings(production_settings(allowed_hosts="", **NO_MAIL_NEEDED), CLEAN_ENV)
    assert {f.code: f.severity for f in findings}["allowed_hosts_missing"] == "fatal"
    demo = check_settings(production_settings(allowed_hosts="", **NO_MAIL_NEEDED), {**CLEAN_ENV, "APP_ENV": "demo"})
    assert {f.code: f.severity for f in demo}["allowed_hosts_missing"] == "warn"
    assert "allowed_hosts_missing" not in {f.code for f in check_settings(production_settings(**NO_MAIL_NEEDED), CLEAN_ENV)}


def test_the_production_stack_allows_the_public_api_host_and_the_health_check_hosts() -> None:
    compose = (REPO / "docker-compose.prod.yml").read_text(encoding="utf-8")
    line = next(ln for ln in compose.splitlines() if ln.strip().startswith("ALLOWED_HOSTS:"))
    for host in ("${API_DOMAIN", "localhost", "127.0.0.1"):
        assert host in line
    # The API healthcheck calls http://localhost:8000/health; Caddy forwards the public host unchanged.
    assert "http://localhost:8000/health" in compose


@pytest.mark.parametrize("path", ["k8s/20-backend.yaml", "helm/agentic-cfo/templates/backend.yaml"])
def test_kubernetes_probes_send_an_allowed_host(path: str) -> None:
    text = (REPO / path).read_text(encoding="utf-8")
    assert text.count("value: localhost") == 2  # readiness and liveness


def _settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, **kw)


def test_the_shipped_defaults_are_30s_and_5s_for_the_api_and_off_for_workers() -> None:
    fields = Settings.model_fields
    assert (fields["db_statement_timeout_ms"].default, fields["db_lock_timeout_ms"].default) == (30_000, 5_000)
    assert (fields["worker_db_statement_timeout_ms"].default, fields["worker_db_lock_timeout_ms"].default) == (0, 0)


def test_api_connections_get_the_default_limits() -> None:
    # Explicit values: the ambient environment (CI) may override the limits.
    assert database.postgres_server_settings(_settings(db_statement_timeout_ms=30_000, db_lock_timeout_ms=5_000), "api") == {"statement_timeout": "30000", "lock_timeout": "5000"}


def test_zero_turns_a_limit_off() -> None:
    s = _settings(db_statement_timeout_ms=0, db_lock_timeout_ms=7000)
    assert database.postgres_server_settings(s, "api") == {"lock_timeout": "7000"}


def test_workers_are_exempt_by_default_and_configurable() -> None:
    off = _settings(worker_db_statement_timeout_ms=0, worker_db_lock_timeout_ms=0)
    assert database.postgres_server_settings(off, "worker") == {}
    s = _settings(worker_db_statement_timeout_ms=900_000)
    assert database.postgres_server_settings(s, "worker") == {"statement_timeout": "900000"}


def test_postgres_engine_carries_the_server_settings_and_sqlite_does_not(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}
    # Another test (random order) may have switched this process to the worker role; this one is about the API's.
    monkeypatch.setattr(database, "_process_role", "api")
    monkeypatch.setattr(database, "create_async_engine", lambda url, **kw: captured.update(kw) or SimpleNamespace(sync_engine="engine"))
    hooks: list[tuple[Any, str, Any]] = []
    monkeypatch.setattr(database.event, "listen", lambda target, name, fn: hooks.append((target, name, fn)))
    pg = _settings(use_sqlite=False, database_url_override="postgresql+asyncpg://u:p@db:5432/x",
                   db_statement_timeout_ms=30_000, db_lock_timeout_ms=5_000)
    monkeypatch.setattr(database, "get_settings", lambda: pg)
    database._build_engine()
    assert captured["connect_args"] == {"server_settings": {"statement_timeout": "30000", "lock_timeout": "5000"}}
    assert hooks == []  # nothing SQLite-specific on Postgres

    captured.clear()
    lite = _settings(use_sqlite=True, database_url_override="sqlite+aiosqlite:///./x.db")
    monkeypatch.setattr(database, "get_settings", lambda: lite)
    database._build_engine()
    assert set(captured["connect_args"]) == {"check_same_thread", "timeout"}
    assert [(t, n, f) for t, n, f in hooks] == [("engine", "connect", database._write_ahead_log)]  # a file database opens in WAL mode


def test_set_process_role_rebuilds_the_engine_and_rejects_unknown_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(database, "_process_role", "api")
    monkeypatch.setattr(database, "_engine", object())
    monkeypatch.setattr(database, "_session_factory", object())
    with pytest.raises(ValueError):
        database.set_process_role("cron")
    database.set_process_role("worker")
    assert database._engine is None and database._session_factory is None and database._process_role == "worker"


def test_both_worker_types_switch_to_the_worker_role_at_startup() -> None:
    from app import worker

    assert worker.WorkerSettings.on_startup is worker._start_crons
    assert worker.MaintenanceWorkerSettings.on_startup is worker._start_maintenance
    src = Path(worker.__file__).read_text(encoding="utf-8")
    assert src.count("_worker_database_limits()") >= 3  # definition + both startups
