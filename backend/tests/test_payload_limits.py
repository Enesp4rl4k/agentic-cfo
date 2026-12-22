"""Robustness bounds on the free-form JSON of an analysis request (`api.payload_limits`): shape only, a plain 422, nothing run."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi import HTTPException

from app.api.payload_limits import (
    BUDGET_MAX_CHARS,
    BUDGET_MAX_VALUES,
    MAX_DEPTH,
    check_budget,
    check_rows,
)
from tests.api_helpers import kullanici


def nested(levels: int) -> dict[str, Any]:
    """A dict nested `levels` containers deep."""
    value: dict[str, Any] = {}
    for _ in range(levels - 1):
        value = {"k": value}
    return value


def test_the_depth_bound_accepts_the_limit_and_refuses_one_more() -> None:
    check_budget(nested(MAX_DEPTH))
    with pytest.raises(HTTPException) as refused:
        check_budget(nested(MAX_DEPTH + 1))
    assert refused.value.status_code == 422 and f"en fazla {MAX_DEPTH} iç içe düzey" in refused.value.detail


def test_a_hostile_depth_is_refused_without_walking_it() -> None:
    with pytest.raises(HTTPException):
        check_budget(nested(5_000))


def test_the_value_count_bound_accepts_the_limit_and_refuses_one_more() -> None:
    check_budget({"items": [1] * (BUDGET_MAX_VALUES - 2)})          # the dict + the list + the items = the limit
    with pytest.raises(HTTPException) as refused:
        check_budget({"items": [1] * (BUDGET_MAX_VALUES - 1)})
    assert "değer olabilir" in refused.value.detail


def test_the_character_bound_accepts_the_limit_and_refuses_one_more() -> None:
    check_budget({"note": "x" * (BUDGET_MAX_CHARS - len("note"))})
    with pytest.raises(HTTPException) as refused:
        check_budget({"note": "x" * (BUDGET_MAX_CHARS - len("note") + 1)})
    assert "karakter olabilir" in refused.value.detail


def test_a_realistic_budget_and_statement_pass() -> None:
    check_budget({"period": "2024-01", "items": [{"category": f"c{i}", "budgeted": 500_000, "lines": [{"m": 1, "v": 2}]} for i in range(200)]})
    check_rows([{"date": "2026-01-02", "description": "Maaş", "amount_cents": 100, "currency": "TRY", "meta": {"a": [1, 2]}} for _ in range(20_000)])


def test_nothing_sent_is_nothing_to_check() -> None:
    check_budget(None)
    check_rows(None)


@pytest.mark.asyncio
async def test_analyze_validates_budget_input_before_anything_else(client) -> None:
    headers, _org, _uid = await kullanici(client, "limit-analyze@example.com")
    over = await client.post("/api/v1/analyze/no-such-job", headers=headers, json={"budget_input": nested(MAX_DEPTH + 1)})
    assert over.status_code == 422 and "iç içe" in over.json()["error"] and "Hiçbir şey çalıştırılmadı" in over.json()["error"]
    # at the boundary the body is accepted: the request goes on and only the missing job is refused
    within = await client.post("/api/v1/analyze/no-such-job", headers=headers, json={"budget_input": nested(MAX_DEPTH)})
    assert within.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/api/v1/ceo/analyze", "/api/v1/ceo/analyze-async"])
async def test_ceo_routes_bound_budget_and_transactions(client, path) -> None:
    headers, _org, _uid = await kullanici(client, f"limit-ceo{path[-5:]}@example.com")
    deep = await client.post(path, headers=headers, json={"budget": nested(MAX_DEPTH + 1)})
    assert deep.status_code == 422 and "Bütçe" in deep.json()["error"] and "iç içe" in deep.json()["error"]
    rows = await client.post(path, headers=headers, json={"transactions": [{"a": nested(MAX_DEPTH)}]})
    assert rows.status_code == 422 and "İşlem listesi" in rows.json()["error"]
    # within the bounds the body is accepted (nothing to analyse here: the route's own answer, not a shape refusal)
    fine = await client.post(path, headers=headers, json={"budget": nested(MAX_DEPTH), "transactions": [{"a": nested(MAX_DEPTH - 2)}]})
    assert "iç içe" not in fine.text and "çok büyük" not in fine.text
