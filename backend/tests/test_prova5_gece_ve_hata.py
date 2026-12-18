"""Pilot rehearsal 5 (2026-12-18), finding 8: the nightly run read a list as if it were a dict; a refused answer names the field."""
from __future__ import annotations

import logging

import pytest
from fastapi.exceptions import ResponseValidationError
from starlette.requests import Request

from app.scheduler import _anomaly_items


def test_the_nightly_run_reads_the_anomaly_list_the_agent_writes():
    found = [{"severity": "high", "title": "a"}, {"severity": "critical", "title": "b"}]
    assert _anomaly_items(found) == found                       # the agent's own shape: a list (it was read as {"items": ...})
    assert _anomaly_items({"items": found}) == found            # the older report shape
    assert _anomaly_items(None) == [] and _anomaly_items([]) == [] and _anomaly_items({"count": 2}) == []
    assert _anomaly_items(["x", 3, {"title": "kept"}]) == [{"title": "kept"}]


@pytest.mark.asyncio
async def test_a_refused_answer_logs_where_it_broke_and_none_of_the_values(caplog):
    from app.main import response_validation_handler

    exc = ResponseValidationError([
        {"type": "string_type", "loc": ("response", "data", "weeks", 3, "receivables", 0, "expected_date"),
         "msg": "Input should be a valid string", "input": "ÖZEL MÜŞTERİ 123456"},
    ])
    request = Request({"type": "http", "method": "GET", "path": "/api/v1/ledger/cash-radar", "headers": [], "query_string": b""})
    with caplog.at_level(logging.ERROR):
        reply = await response_validation_handler(request, exc)
    assert reply.status_code == 500
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "response.data.weeks.3.receivables.0.expected_date:string_type" in text
    assert "ÖZEL MÜŞTERİ" not in text and "123456" not in text
