"""scripts/demo-watch.sh --dry-run: the server-side watch, tested without Docker, network or a clock.

The dry-run path takes every input from DRY_* variables and posts no webhook. These tests pin the thresholds, the exit
codes, the one-line-per-check output, that no secret can reach the output, and that the script stays POSIX sh.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "demo-watch.sh"
SH = shutil.which("dash") or shutil.which("sh") or shutil.which("bash")
pytestmark = pytest.mark.skipif(SH is None, reason="no POSIX shell on this machine")

CHECKS = ("disk_root", "disk_docker", "svc_caddy", "svc_postgres", "svc_redis", "svc_backend", "svc_worker",
          "svc_worker-maintenance", "svc_frontend", "svc_migrate", "http_api", "http_frontend", "cert_api",
          "cert_frontend", "golden")


def run(tmp_path: Path, *args: str, **env: str) -> tuple[int, dict[str, str], str]:
    full = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "ALERT_", "CLOUDFLARE_", "DEMO_"))}
    full.update(WATCH_STATE_DIR=str(tmp_path / "state"), WATCH_LOG=str(tmp_path / "watch.log"), **env)
    proc = subprocess.run([SH, str(SCRIPT), "--dry-run", *args], capture_output=True, text=True, env=full, timeout=120)
    assert proc.returncode in (0, 2), proc.stderr
    levels: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        parts = line.split(" ", 3)
        if len(parts) >= 3:
            levels[parts[2]] = parts[1]
    return proc.returncode, levels, proc.stdout


def test_all_green_prints_one_ok_line_per_check_and_exits_zero(tmp_path: Path) -> None:
    code, levels, out = run(tmp_path)
    assert code == 0
    for name in CHECKS:
        assert levels[name] == "OK", (name, out)
    assert "SUMMARY crit=0 warn=0" in out
    assert len(out.strip().splitlines()) == len(CHECKS) + 1  # exactly one line per check, plus the summary


@pytest.mark.parametrize(("pct", "level"), [(79, "OK"), (80, "WARN"), (89, "WARN"), (90, "CRIT"), (100, "CRIT")])
def test_disk_thresholds(tmp_path: Path, pct: int, level: str) -> None:
    code, levels, _ = run(tmp_path, DRY_DISK_ROOT=str(pct), DRY_DISK_DOCKER=str(pct))
    assert levels["disk_root"] == level and levels["disk_docker"] == level
    assert code == (2 if level == "CRIT" else 0)


@pytest.mark.parametrize(("days", "level"), [(60, "OK"), (14, "OK"), (13, "WARN"), (3, "WARN"), (2, "CRIT"), (-1, "CRIT")])
def test_certificate_thresholds(tmp_path: Path, days: int, level: str) -> None:
    code, levels, _ = run(tmp_path, DRY_CERT_DAYS_API=str(days))
    assert levels["cert_api"] == level and levels["cert_frontend"] == "OK"
    assert code == (2 if level == "CRIT" else 0)


def test_service_states(tmp_path: Path) -> None:
    ps = "\n".join([
        "caddy|running|healthy|0", "postgres|running|starting|0", "redis|exited||1", "backend|running|unhealthy|0",
        "worker|running||0", "worker-maintenance|running|healthy|0", "migrate|exited||1",
    ])  # frontend is missing altogether
    code, levels, _ = run(tmp_path, DRY_PS=ps)
    assert code == 2
    assert levels["svc_caddy"] == "OK" and levels["svc_worker"] == "OK"
    assert levels["svc_postgres"] == "WARN"
    assert levels["svc_redis"] == levels["svc_backend"] == levels["svc_frontend"] == levels["svc_migrate"] == "CRIT"


def test_http_failure_is_critical(tmp_path: Path) -> None:
    code, levels, _ = run(tmp_path, DRY_HTTP_API="502", DRY_HTTP_FRONTEND="000")
    assert code == 2 and levels["http_api"] == levels["http_frontend"] == "CRIT"


@pytest.mark.parametrize(("golden", "level"), [
    ("DEMO golden org ready (statements: all, 3 days old)", "OK"),
    ("WARN  [demo_golden_stale] the golden org's sample statements are 9 days old", "WARN"),
    ("WARN  [demo_golden_missing] DEMO_MODE=true but the golden demo org is not ready", "CRIT"),
    ("Traceback: could not connect", "WARN"),
])
def test_golden_signal(tmp_path: Path, golden: str, level: str) -> None:
    code, levels, _ = run(tmp_path, DRY_GOLDEN=golden)
    assert levels["golden"] == level
    assert code == (2 if level == "CRIT" else 0)


def test_fast_skips_golden_and_cloudflare_range_check(tmp_path: Path) -> None:
    _, levels, out = run(tmp_path, "--fast", DRY_GOLDEN="WARN [demo_golden_missing]", CLOUDFLARE_PROXY="on", DRY_CF_REMOTE="x")
    assert levels["golden"] == "SKIP" and levels["cf_ranges"] == "SKIP" and "CRIT" not in out


def test_cloudflare_range_drift_warns_only_in_cloudflare_mode(tmp_path: Path) -> None:
    _, levels, _ = run(tmp_path, CLOUDFLARE_PROXY="on", DRY_CF_REMOTE="differs")
    assert levels["cf_ranges"] == "WARN"
    _, levels, _ = run(tmp_path, CLOUDFLARE_PROXY="on")
    assert levels["cf_ranges"] == "OK"
    _, levels, _ = run(tmp_path, CLOUDFLARE_PROXY="off", DRY_CF_REMOTE="differs")
    assert "cf_ranges" not in levels


def test_webhook_is_dry_run_only_and_never_carries_secrets(tmp_path: Path) -> None:
    secret = "https://hooks.example.invalid/T000/SECRET-TOKEN-123"
    _, _, out = run(tmp_path, ALERT_WEBHOOK_URL=secret, DRY_DISK_ROOT="95", POSTGRES_PASSWORD="hunter2-hunter2")
    assert "WEBHOOK (dry-run)" in out and "disk_root" in out
    assert "SECRET-TOKEN-123" not in out and "hunter2" not in out
    assert "SECRET-TOKEN-123" not in (tmp_path / "watch.log").read_text(encoding="utf-8")


def test_alert_is_not_repeated_until_the_problem_set_changes_then_recovery_is_announced(tmp_path: Path) -> None:
    hook = {"ALERT_WEBHOOK_URL": "https://hooks.example.invalid/x"}
    assert "WEBHOOK" in run(tmp_path, DRY_DISK_ROOT="95", **hook)[2]
    assert "WEBHOOK" not in run(tmp_path, DRY_DISK_ROOT="96", **hook)[2]          # same problem, number moved: quiet
    assert "WEBHOOK" in run(tmp_path, DRY_DISK_ROOT="95", DRY_HTTP_API="500", **hook)[2]   # a new problem
    assert "giderildi" in run(tmp_path, **hook)[2]                                 # recovery message once
    assert "WEBHOOK" not in run(tmp_path, **hook)[2]


def test_unknown_option_exits_64() -> None:
    proc = subprocess.run([SH, str(SCRIPT), "--nope"], capture_output=True, text=True, timeout=30)
    assert proc.returncode == 64


def test_script_is_posix_sh() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n") and "\r" not in text
    for bashism in ("[[", "local ", "declare ", "function ", "<<<", "${!", "source "):
        assert bashism not in text, bashism
    if shutil.which("shellcheck"):
        proc = subprocess.run(["shellcheck", "-s", "sh", str(SCRIPT)], capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stdout
