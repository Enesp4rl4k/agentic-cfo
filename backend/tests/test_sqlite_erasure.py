"""Erasing a company must leave no customer name or amount in the local SQLite files: the LangGraph checkpoints and
the agent memory (rehearsal 17.12.2026: `langgraph_checkpoints.sqlite` still held them after the erasure job).

A DELETE alone leaves the bytes in free pages and the WAL, so the proof here is a byte scan of the file, free pages
included, for names planted before the erasure. The first test shows the scan CAN see them (a plain DELETE leaves them),
so a green second test means something.
"""
from __future__ import annotations

import shutil
import sqlite3
import uuid
from pathlib import Path

import pytest

from app.services.checkpoint_data import erase_org_checkpoints_file
from app.services.privacy import ephemeral
from app.services.sqlite_erasure import erase_org_agent_memory_file

pytest.importorskip("langgraph.checkpoint.sqlite")

ERASED_NAMES = ("ORNEK MARKET LTD", "ANADOLU UN SANAYI", "RESTORAN LEZZET", "362299.50")
KEPT_NAMES = ("BASKA SIRKET MUSTERISI", "777888.25")


def _files(path: Path) -> list[Path]:
    return [p for p in (path, Path(f"{path}-wal"), Path(f"{path}-shm"), Path(f"{path}-journal")) if p.exists()]


def _bytes(path: Path) -> bytes:
    return b"".join(p.read_bytes() for p in _files(path))


def _plant_checkpoints(path: Path, org: str, job: str, names: tuple[str, ...], runs: int = 4) -> None:
    from langgraph.checkpoint.base import empty_checkpoint
    from langgraph.checkpoint.sqlite import SqliteSaver

    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    saver = SqliteSaver(conn)
    for run in range(runs):
        thread = f"{org}:{job}:{uuid.uuid4()}" if org else f"{job}-{run}"
        cfg = {"configurable": {"thread_id": thread, "checkpoint_ns": ""}}
        cp = empty_checkpoint()
        cp["channel_values"] = {"transactions": [{"vendor": n, "note": n * 20, "amount": n} for n in names]}
        cfg = saver.put(cfg, cp, {"source": "loop", "step": run, "writes": {}}, {})
        saver.put_writes(cfg, [("transactions", {"vendor": names[0] * 30})], task_id=str(uuid.uuid4()))
    conn.commit()
    conn.close()


def test_the_scan_sees_names_after_a_plain_delete_so_the_erasure_test_is_not_blind(tmp_path):
    org, job = str(uuid.uuid4()), str(uuid.uuid4())
    path = tmp_path / "cp.sqlite"
    _plant_checkpoints(path, org, job, ERASED_NAMES)
    assert all(n.encode() in _bytes(path) for n in ERASED_NAMES)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA secure_delete=OFF")  # some builds (Debian's) default to ON; the control must not depend on it
    conn.execute("DELETE FROM checkpoints")
    conn.execute("DELETE FROM writes")
    conn.commit()
    conn.close()
    assert any(n.encode() in _bytes(path) for n in ERASED_NAMES), "a plain DELETE should leave names in free pages"


def test_erasing_a_company_leaves_no_planted_name_in_the_checkpoint_file_free_pages_included(tmp_path):
    org, other, job, other_job = (str(uuid.uuid4()) for _ in range(4))
    path = tmp_path / "cp.sqlite"
    _plant_checkpoints(path, org, job, ERASED_NAMES)
    _plant_checkpoints(path, other, other_job, KEPT_NAMES)
    assert all(n.encode() in _bytes(path) for n in (*ERASED_NAMES, *KEPT_NAMES))

    deleted = erase_org_checkpoints_file(str(path), org, [job])
    assert deleted == 4
    data = _bytes(path)
    assert not [n for n in ERASED_NAMES if n.encode() in data], "a planted name survived in the file (or its WAL)"
    assert all(n.encode() in data for n in KEPT_NAMES)                    # another company's threads are untouched
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM checkpoints WHERE thread_id LIKE ?", (f"{org}:%",)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM checkpoints WHERE thread_id LIKE ?", (f"{other}:%",)).fetchone()[0] == 4
    conn.close()


def test_threads_written_before_organisations_were_namespaced_go_with_the_companys_jobs(tmp_path):
    org, job, other_job = (str(uuid.uuid4()) for _ in range(3))
    path = tmp_path / "cp.sqlite"
    _plant_checkpoints(path, "", job, ERASED_NAMES, runs=2)             # thread "<job>-<n>": no organisation, no colon
    _plant_checkpoints(path, "", other_job, KEPT_NAMES, runs=2)
    assert erase_org_checkpoints_file(str(path), org, [job]) == 2
    data = _bytes(path)
    assert not [n for n in ERASED_NAMES if n.encode() in data] and all(n.encode() in data for n in KEPT_NAMES)


def test_a_missing_file_or_table_is_nothing_to_erase(tmp_path):
    org = str(uuid.uuid4())
    assert erase_org_checkpoints_file(str(tmp_path / "none.sqlite"), org) == 0
    empty = tmp_path / "empty.sqlite"
    sqlite3.connect(empty).close()
    assert erase_org_checkpoints_file(str(empty), org) == 0
    assert erase_org_agent_memory_file(str(tmp_path / "none.db"), org) == 0
    assert erase_org_agent_memory_file(":memory:", org) == 0


def test_the_erasure_refuses_an_id_that_is_not_a_uuid_before_touching_the_file(tmp_path):
    from app.services.privacy.erasure_cleanup import InvalidTargetError

    path = tmp_path / "cp.sqlite"
    _plant_checkpoints(path, str(uuid.uuid4()), str(uuid.uuid4()), KEPT_NAMES)
    before = _bytes(path)
    for bad in ("%", "None", "", "x' OR '1'='1"):
        with pytest.raises(InvalidTargetError):
            erase_org_checkpoints_file(str(path), bad)
    with pytest.raises(InvalidTargetError):
        erase_org_checkpoints_file(str(path), str(uuid.uuid4()), ["%"])
    assert _bytes(path) == before


def test_agent_memory_db_is_scrubbed_too(tmp_path):
    from app.services.agent_memory import EpisodeRecord, _SQLiteBackend

    org, other = str(uuid.uuid4()), str(uuid.uuid4())
    path = tmp_path / "agent_memory.db"
    backend = _SQLiteBackend(str(path))
    for who, names in ((org, ERASED_NAMES), (other, KEPT_NAMES)):
        for i in range(6):
            backend.save(EpisodeRecord(org_id=who, agent="cfo", period=f"2026-{i + 1:02d}", summary=names[0] * 10,
                                       narrative=" ".join(names) * 5, confidence=0.9, job_id=str(uuid.uuid4()), tags=[]))
    assert all(n.encode() in _bytes(path) for n in ERASED_NAMES)
    assert erase_org_agent_memory_file(str(path), org) == 6
    data = _bytes(path)
    assert not [n for n in ERASED_NAMES if n.encode() in data] and all(n.encode() in data for n in KEPT_NAMES)


async def test_the_erasure_job_erases_both_files_and_reports_it(tmp_path, monkeypatch):
    """Through `cleanup_ephemeral`, the step the erasure job (and its final sweep) runs after the commit."""
    from app.config import get_settings
    from app.services import agent_memory as am

    org, job = str(uuid.uuid4()), str(uuid.uuid4())
    cp, mem = tmp_path / "cp.sqlite", tmp_path / "agent_memory.db"
    _plant_checkpoints(cp, org, job, ERASED_NAMES)
    backend = am._SQLiteBackend(str(mem))
    backend.save(am.EpisodeRecord(org_id=org, agent="cfo", period="2026-12", summary=ERASED_NAMES[0],
                                  narrative=ERASED_NAMES[1], confidence=0.9, job_id=job, tags=[]))
    monkeypatch.setattr(get_settings(), "checkpoint_sqlite_path", str(cp))
    monkeypatch.setattr(get_settings(), "use_sqlite", True)
    monkeypatch.delenv("LANGGRAPH_CHECKPOINT", raising=False)
    store = am.AgentMemoryStore(backend="memory")
    store._backend = backend
    monkeypatch.setattr(am, "_default_store", store)

    counts = await ephemeral.cleanup_ephemeral(org, [], [job])
    assert counts["checkpoints_deleted_local"] == 4 and counts["agent_memory_deleted"] == 1
    assert "checkpoints_failed" not in counts
    for p in (cp, mem):
        assert not [n for n in ERASED_NAMES if n.encode() in _bytes(p)]
    # Run again (the final sweep does): nothing left, nothing fails.
    again = await ephemeral.cleanup_ephemeral(org, [], [job])
    assert again["checkpoints_deleted_local"] == 0 and "checkpoints_failed" not in again


def test_a_postgres_deployment_never_touches_a_local_sqlite_path(tmp_path, monkeypatch):
    from app.config import get_settings

    cp = tmp_path / "cp.sqlite"
    org, job = str(uuid.uuid4()), str(uuid.uuid4())
    _plant_checkpoints(cp, org, job, ERASED_NAMES)
    before = _bytes(cp)
    monkeypatch.setattr(get_settings(), "checkpoint_sqlite_path", str(cp))
    monkeypatch.setattr(get_settings(), "use_sqlite", False)
    monkeypatch.delenv("LANGGRAPH_CHECKPOINT", raising=False)
    assert ephemeral._checkpoints_delete_local(org, [job]) == 0
    assert _bytes(cp) == before
    shutil.rmtree(tmp_path, ignore_errors=True)
