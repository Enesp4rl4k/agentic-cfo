"""docker-compose.demo-public.yml: the public demo stack must stay closed by construction.

Pure file checks (no Docker, no app imports). What they pin: only Caddy publishes ports (80/443), Postgres and Redis sit
on an `internal: true` network, no secret has a default, the frontend is BUILT with NEXT_PUBLIC_DEMO_MODE=true (the
variable is inlined at build time, frontend/Dockerfile), mail stays off, nothing is shared with the production stack,
and the localhost demo compose passes the same build args.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPOSE = REPO_ROOT / "docker-compose.demo-public.yml"
SECRETS = ("POSTGRES_PASSWORD", "BACKEND_SECRET_KEY", "NEXTAUTH_SECRET", "ERASURE_PSEUDONYM_SECRET")


def _doc() -> dict[str, Any]:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def _env(service: dict[str, Any]) -> dict[str, str]:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) for item in env)
    return {k: str(v) for k, v in env.items()}


def test_only_caddy_publishes_ports_and_only_80_443() -> None:
    for name, svc in _doc()["services"].items():
        ports = [str(p) for p in svc.get("ports") or []]
        if name != "caddy":
            assert not ports, f"{name} publishes {ports}"
            continue
        assert ports, "caddy publishes nothing"
        for p in ports:
            assert re.fullmatch(r"(80:80|443:443)(/udp)?", p), p


def test_postgres_and_redis_are_internal_only() -> None:
    doc = _doc()
    assert doc["networks"]["internal"]["internal"] is True
    for name in ("postgres", "redis", "migrate"):
        assert list(doc["services"][name]["networks"]) == ["internal"], name
    for name, svc in doc["services"].items():
        if name not in ("postgres", "redis"):
            assert "internal" in svc["networks"] or name in ("caddy", "frontend"), name


def test_secrets_are_required_and_have_no_default() -> None:
    text = COMPOSE.read_text(encoding="utf-8")
    for var in SECRETS:
        assert f"${{{var}:?" in text, f"{var} is not required with ${{VAR:?msg}}"
        assert not re.search(r"\$\{" + var + r":?-", text), f"{var} has a default"
    # No literal password anywhere (the localhost demo's `demo-local-only`, `changeme`, ...).
    for literal in ("demo-local-only", "changeme", "change-me", "password123"):
        assert literal not in text.lower(), literal
    for svc in _doc()["services"].values():
        for key, value in _env(svc).items():
            if any(w in key for w in ("PASSWORD", "SECRET")):
                assert value.startswith("${") and ":?" in value, f"{key}={value!r}"


def test_demo_mode_is_on_but_not_declared_production_and_mail_is_off() -> None:
    env = _env(_doc()["services"]["backend"])
    assert env["DEMO_MODE"] == "true"
    assert env["APP_ENV"] == "demo"          # production/staging + DEMO_MODE is FATAL in the preflight
    assert env["REGISTRATION_MODE"] == "closed"
    assert env["OUTBOX_TRANSPORT"] == "noop"  # guests own their org: nothing may send mail
    assert not [k for k in env if k.startswith("SMTP_")]
    assert env["SCHEDULER_PROCESS"] == "worker" and env["TRUSTED_PROXY_COUNT"] == "1"


def test_crons_run_in_the_worker_only() -> None:
    services = _doc()["services"]
    for name in ("backend", "worker", "worker-maintenance"):
        assert _env(services[name])["SCHEDULER_PROCESS"] == "worker", name
    assert services["worker"]["command"] == ["arq", "app.worker.WorkerSettings"]


def test_frontend_is_built_with_the_demo_flag_and_gets_no_backend_secret() -> None:
    frontend = _doc()["services"]["frontend"]
    assert frontend["build"]["args"]["NEXT_PUBLIC_DEMO_MODE"] == "true"
    assert frontend["build"]["args"]["NEXT_PUBLIC_API_URL"].startswith("https://")
    assert "env_file" not in frontend
    assert "POSTGRES_PASSWORD" not in _env(frontend) and "BACKEND_SECRET_KEY" not in _env(frontend)


def test_the_localhost_demo_compose_bakes_the_flag_at_build_time_too() -> None:
    doc = yaml.safe_load((REPO_ROOT / "docker-compose.demo.yml").read_text(encoding="utf-8"))
    args = doc["services"]["frontend"]["build"]["args"]
    assert args["NEXT_PUBLIC_DEMO_MODE"] == "true"
    assert args["NEXT_PUBLIC_API_URL"] == "http://localhost:8000"


def test_nothing_is_shared_with_the_production_stack() -> None:
    doc, prod = _doc(), yaml.safe_load((REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
    assert doc["name"] == "aicfo-demo-public"
    names = {v["name"] for v in doc["volumes"].values()} | {n["name"] for n in doc["networks"].values()}
    assert all(n.startswith("aicfo-demo-public_") for n in names), names
    images = {s["image"].split(":")[0] for s in doc["services"].values() if "build" in s}
    prod_images = {s["image"].split(":")[0] for s in prod["services"].values() if "image" in s and "build" in s}
    assert not images & prod_images, images & prod_images


def test_every_long_running_service_has_limits_healthcheck_restart_and_log_rotation() -> None:
    for name, svc in _doc()["services"].items():
        assert svc.get("mem_limit") and svc.get("cpus"), name
        assert svc["logging"]["options"]["max-size"], name
        if name == "migrate":
            assert svc["restart"] == "no"
            continue
        assert svc["restart"] == "unless-stopped", name
        assert "healthcheck" in svc, name
