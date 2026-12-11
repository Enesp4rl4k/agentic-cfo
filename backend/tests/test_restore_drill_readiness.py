"""The restore drill waits for the scratch Postgres over TCP, never the unix socket.

The postgres image's entrypoint starts a temporary server for initdb that listens on the unix
socket only. A socket `pg_isready` passes against it and fails again when it stops, so the drill
reported "postgres did not start" on a healthy host (CI, master 72acf442). TCP is answered by the
real server only. The drill is the owner's proof that a backup restores, so a false failure there
costs trust in the one check that matters.
"""
from __future__ import annotations

import re
from pathlib import Path

DRILL = Path(__file__).resolve().parents[2] / "scripts" / "restore-drill.sh"


def test_every_readiness_check_uses_tcp() -> None:
    calls = [ln for ln in DRILL.read_text(encoding="utf-8").splitlines() if "pg_isready" in ln and not ln.lstrip().startswith("#")]
    assert calls, "the drill must check readiness"
    for ln in calls:
        assert re.search(r"-h\s+127\.0\.0\.1", ln), f"socket readiness check: {ln.strip()}"


def test_one_answer_is_not_enough() -> None:
    text = DRILL.read_text(encoding="utf-8")
    assert "ok_in_a_row -ge 2" in text
