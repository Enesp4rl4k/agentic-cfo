"""scripts/route_sweep.py: the instance-vs-checkout route cross-check (no server needed)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("route_sweep", ROOT / "scripts" / "route_sweep.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sweep = _load()
LOCAL = {"/api/v1/a": {"get": {}}, "/api/v1/b": {"post": {}, "get": {}}}


def test_no_remote_schema_is_skipped_not_failed() -> None:
    for remote in (None, {}):
        assert "skipped" in sweep.cross_check(LOCAL, remote)


def test_identical_route_sets_match() -> None:
    same = {"/api/v1/b": {"get": {}, "post": {}}, "/api/v1/a": {"get": {}}}
    assert "matches" in sweep.cross_check(LOCAL, same)


def test_a_difference_fails_and_names_the_routes() -> None:
    remote = {"/api/v1/a": {"get": {}}, "/api/v1/old": {"get": {}}}
    with pytest.raises(SystemExit) as exc:
        sweep.cross_check(LOCAL, remote)
    text = str(exc.value)
    assert exc.value.code != 0
    assert "POST /api/v1/b (repo only)" in text
    assert "GET /api/v1/old (instance only)" in text
    assert "--allow-route-mismatch" in text


def test_a_method_difference_alone_is_a_mismatch() -> None:
    remote = {"/api/v1/a": {"get": {}}, "/api/v1/b": {"get": {}}}
    with pytest.raises(SystemExit):
        sweep.cross_check(LOCAL, remote)


def test_only_twenty_routes_are_named() -> None:
    remote = {f"/api/v1/r{i:02d}": {"get": {}} for i in range(30)}
    with pytest.raises(SystemExit) as exc:
        sweep.cross_check({}, remote)
    text = str(exc.value)
    assert text.count("(instance only)") == 20
    assert "and 10 more" in text


def test_allow_flag_downgrades_to_a_warning() -> None:
    message = sweep.cross_check(LOCAL, {"/api/v1/x": {"get": {}}}, allow_mismatch=True)
    assert message.startswith("WARNING")
    assert "GET /api/v1/x (instance only)" in message


def test_the_flag_is_wired_through_main() -> None:
    import inspect

    assert "allow_mismatch=args.allow_route_mismatch" in inspect.getsource(sweep.main)
