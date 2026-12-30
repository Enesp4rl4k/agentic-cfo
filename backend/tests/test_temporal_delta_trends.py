"""`POST /temporal/delta` and `/temporal/trends` answered 500 to every request: they awaited two synchronous methods
whose database path had been cut down to `return None` / `return []`."""
from __future__ import annotations

from typing import Any

import pytest_asyncio

from tests.api_helpers import bellek_istemcisi, kullanici


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def record(client, headers, agent: str, *events: tuple[str, dict[str, Any]]) -> None:
    for period, metrics in events:
        r = await client.post("/api/v1/temporal/record", json={"agent": agent, "period": period, "metrics": metrics}, headers=headers)
        assert r.status_code == 200, r.text


async def delta(client, headers, agent: str, metrics: dict[str, Any], period: str = "current") -> dict[str, Any]:
    r = await client.post("/api/v1/temporal/delta", json={
        "agent": agent, "current_metrics": metrics, "current_period": period}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def trends(client, headers, agent: str, **body: Any) -> dict[str, dict[str, Any]]:
    r = await client.post("/api/v1/temporal/trends", json={"agent": agent, **body}, headers=headers)
    assert r.status_code == 200, r.text
    return {t["metric"]: t for t in r.json()["data"]["trends"]}


async def test_the_change_since_the_last_recorded_period(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cfo", ("2026-09", {"revenue": 500}), ("2026-10", {"revenue": 1000, "net_margin": 0.1}))
    data = (await delta(client, headers, "cfo", {"revenue": 1200}))["data"]
    assert data["previous_period"] == "2026-10"
    [row] = data["deltas"]                      # the margin is missing now: no row, not a fall to 0
    assert (row["metric"], row["abs_change"], row["pct_change"], row["direction"]) == ("revenue", 200, 20.0, "up")


async def test_a_period_is_not_compared_with_itself(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cfo", ("2026-09", {"revenue": 500}), ("2026-10", {"revenue": 1000}))
    assert (await delta(client, headers, "cfo", {"revenue": 1000}, "2026-10"))["data"]["previous_period"] == "2026-09"


async def test_a_change_from_zero_has_no_percentage(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cfo", ("2026-10", {"revenue": 0}))
    [row] = (await delta(client, headers, "cfo", {"revenue": 1000}))["data"]["deltas"]
    assert (row["abs_change"], row["pct_change"], row["direction"]) == (1000, None, "up")


async def test_no_history_and_another_companys_history_give_no_comparison(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    other, _, _ = await kullanici(client, "b@b.com")
    await record(client, other, "cfo", *((f"2026-0{m}", {"revenue": m}) for m in range(1, 6)))
    body = await delta(client, headers, "cfo", {"revenue": 1})
    assert body["data"] is None and body["error"]
    assert await trends(client, headers, "cfo") == {}


async def test_the_operations_score_counts_problems(client):
    """0-10, higher = worse (`coo/orchestrator`), like the technology score."""
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "coo", ("2026-10", {"overall_ops_score": 4.0}))
    data = (await delta(client, headers, "coo", {"overall_ops_score": 8.0}))["data"]
    assert data["deltas"][0]["is_positive"] is False and data["flags"] == ["overall_ops_score: +100.0%"]


async def test_a_trend_over_the_recorded_periods(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    # Recorded out of order, and October twice: the later record is the one that counts.
    await record(client, headers, "cfo", ("2026-10", {"revenue": 999}), ("2026-08", {"revenue": 100}),
                 ("2026-09", {"revenue": 200}), ("2026-10", {"revenue": 300, "net_margin": 0.1}))
    found = await trends(client, headers, "cfo")
    assert set(found) == {"revenue"}            # one margin is not a trend
    assert (found["revenue"]["periods"], found["revenue"]["values"]) == (["2026-08", "2026-09", "2026-10"], [100, 200, 300])
    assert (found["revenue"]["trend"], found["revenue"]["slope"], found["revenue"]["r_squared"]) == ("rising", 100, 1)


async def test_reruns_of_one_month_are_not_a_trend(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cfo", *(("2026-10", {"revenue": v}) for v in (100, 200, 300)))
    assert await trends(client, headers, "cfo") == {}


async def test_a_month_is_not_compared_with_a_quarter(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cfo", ("2026-Q2", {"revenue": 3000}), ("2026-08", {"revenue": 900}), ("2026-Q3", {"revenue": 3300}))
    assert (await delta(client, headers, "cfo", {"revenue": 1000}, "2026-09"))["data"]["previous_period"] == "2026-08"
    assert (await delta(client, headers, "cfo", {"revenue": 3600}, "2026-Q4"))["data"]["previous_period"] == "2026-Q3"
    assert await trends(client, headers, "cfo") == {}       # two quarters and a month are not three points
