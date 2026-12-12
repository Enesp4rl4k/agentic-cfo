"""Edge timeouts in deploy/Caddyfile: pure text checks (no Caddy binary).

`caddy validate` of the real file runs in CI (scripts/stack-ci.sh, caddy:2.8-alpine). These tests pin the numbers
that must stay consistent with the application: the upload cap and the long upstream response timeout.
"""
from __future__ import annotations

import re
from pathlib import Path

from app.config import Settings

CADDYFILE = (Path(__file__).resolve().parents[2] / "deploy" / "Caddyfile").read_text(encoding="utf-8")
CODE = "\n".join(line.split("#", 1)[0] for line in CADDYFILE.splitlines())


def _seconds(value: str) -> int:
    n, unit = re.fullmatch(r"(\d+)([sm])", value).groups()
    return int(n) * (60 if unit == "m" else 1)


def _directive(name: str) -> str:
    m = re.search(rf"^\s*{name}\s+(\S+)\s*$", CODE, re.M)
    assert m, f"{name} missing from deploy/Caddyfile"
    return m.group(1)


def test_slow_client_timeouts_are_explicit():
    block = re.search(r"timeouts\s*\{(.*?)\}", CODE, re.S)
    assert block, "no servers > timeouts block"
    for name in ("read_header", "read_body", "idle"):
        assert re.search(rf"^\s*{name}\s+\d+[sm]\s*$", block.group(1), re.M), name
    assert _seconds(_directive("read_header")) <= 30


def test_write_timeout_is_not_set_because_it_would_cut_sse_and_long_requests():
    assert not re.search(r"^\s*write\s", CODE, re.M)


def test_upload_limit_and_body_timeout_fit_the_largest_allowed_upload():
    cap_mb = Settings.model_fields["max_upload_size_mb"].default
    edge_mb = int(re.search(r"max_size\s+(\d+)MB", CODE).group(1))
    assert edge_mb > cap_mb, "edge limit must leave multipart headroom over MAX_UPLOAD_SIZE_MB"
    # The edge-sized body must still arrive within read_body at 0.5 Mbit/s.
    assert edge_mb * 8 / 0.5 <= _seconds(_directive("read_body"))


def test_long_requests_keep_their_upstream_response_timeout():
    assert _seconds(_directive("response_header_timeout")) >= 300
    assert _seconds(_directive("idle")) >= 60
