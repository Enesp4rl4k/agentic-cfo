"""orjson is installed (langsmith, langgraph-checkpoint-postgres and langgraph-sdk require it) but the app never reaches it.

orjson 3.13.0 has open advisories with no fixed release (docs/ops/dependency-audit.md). They matter only if data of the
risky shape (deep or large lists, attacker-keyed objects) reaches `orjson.dumps` / `orjson.loads`. This test records,
with a wrapper that changes nothing, whether a checkpointed CFO-style run, fed with free-form nested user data
(`budget_input`), lists, tuples and text from a statement, ever calls orjson. It must not. If a langgraph upgrade moves
the checkpointer onto orjson, this test fails and the advisories become reachable: decide then, in review.

The positive control proves the wrapper sees a call when there is one (LangSmith's serializer, off in this app).
"""
from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.agents.checkpointer import checkpoint_config, reset_checkpointer


@pytest.fixture
def orjson_calls(monkeypatch):
    import orjson
    from langsmith._internal import _orjson as ls_orjson

    calls: list[tuple[str, str]] = []

    def spy(name: str, real):
        def wrapper(*args, **kwargs):
            calls.append((name, type(args[0]).__name__ if args else "-"))  # only the TYPE of the argument is recorded
            return real(*args, **kwargs)

        return wrapper

    for mod in (orjson, ls_orjson):
        for fn in ("dumps", "loads"):
            monkeypatch.setattr(mod, fn, spy(f"{mod.__name__}.{fn}", getattr(mod, fn)))
    return calls


def _nested(depth: int) -> Any:
    value: Any = {"leaf": 1}
    for _ in range(depth):
        value = {"k": [value, "x"]}
    return value


async def _run(saver_backend: str, monkeypatch, tmp_path) -> dict[str, Any]:
    from langgraph.graph import END, StateGraph

    import app.agents.checkpointer as cp
    from app.agents.state import CFOState

    monkeypatch.setenv("LANGGRAPH_CHECKPOINT", saver_backend)
    monkeypatch.setattr(cp, "_CHECKPOINTER", None)
    saver = cp._sqlite_saver(str(tmp_path / "cp.sqlite")) if saver_backend == "sqlite" else cp._memory_saver()

    def ingest(state: CFOState) -> dict[str, Any]:
        rows = [{"description": "HAVALE <b>{\"a\":[[1]]}</b> \u00fc\u015f", "amount": 100, "tags": ("a", "b")}] * 50
        return {"transactions": rows, "raw_text": "x" * 1000}

    def report(state: CFOState) -> dict[str, Any]:
        return {"dashboard_json": {"rows": [[1, 2], [3, 4]], "budget": state.get("budget_input")}}

    graph = StateGraph(CFOState)
    graph.add_node("ingest", ingest)
    graph.add_node("report", report)
    graph.set_entry_point("ingest")
    graph.add_edge("ingest", "report")
    graph.add_edge("report", END)
    compiled = graph.compile(checkpointer=saver)

    org = str(uuid.uuid4())
    config = checkpoint_config("job-1", org_id=org, run_id=uuid.uuid4().hex)
    result = await compiled.ainvoke({"job_id": "job-1", "budget_input": _nested(20), "logs": []}, config=config)
    # and read it back, as a resume would
    assert saver.get_tuple(config) is not None
    reset_checkpointer()
    return result


@pytest.mark.parametrize("backend", ["memory", "sqlite"])
async def test_checkpointed_run_with_nested_user_data_never_calls_orjson(backend, orjson_calls, monkeypatch, tmp_path):
    result = await _run(backend, monkeypatch, tmp_path)
    assert result["dashboard_json"]["rows"] == [[1, 2], [3, 4]]
    assert orjson_calls == [], f"the checkpointer path now reaches orjson: {orjson_calls}"


def test_positive_control_the_spy_sees_langsmith_serialisation(orjson_calls):
    from langsmith.client import _dumps_json

    _dumps_json({"a": [1, 2]})
    assert orjson_calls, "the spy saw nothing: the test above proves nothing"
