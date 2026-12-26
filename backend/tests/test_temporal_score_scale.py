"""Recorded technology scores are compared only when both say they are on the CTO's scale."""
from __future__ import annotations

import json

import pytest

from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_temporal_auto_record import URL, _events
from tests.test_temporal_delta_trends import (  # noqa: F401 - `client` is a fixture
    client,
    delta,
    record,
    trends,
)

KNOWN = {"score_scale": "risk_0_10"}


async def _auto_recorded(cto_summary: dict) -> tuple[dict, dict]:
    from app.services.company_context import get_company_context, save_company_context

    async with bellek_istemcisi() as c:
        headers, org_id, _ = await kullanici(c, "a@a.com")
        async with c._maker() as db:
            ctx = await get_company_context(org_id, db)
            ctx.last_cto_result = {"cto_summary": cto_summary}
            await save_company_context(ctx, db)
        r = await c.post(URL, json={"agent": "cto", "period": "2026-06"}, headers=headers)
        [event] = await _events(c)
        return r.json(), json.loads(event.metrics)


@pytest.mark.parametrize("known_by", [KNOWN, {"component_scores": {"infra": 4.0}}])
async def test_a_new_record_says_which_scale_its_score_is_on(known_by):
    answer, metrics = await _auto_recorded({"overall_health_score": 4.0, **known_by})
    assert metrics == {"overall_health_score": 4.0, **KNOWN}
    assert answer["metrics_recorded"] == 1          # the label is not a figure


async def test_a_score_of_unknown_scale_is_recorded_without_a_label():
    _, metrics = await _auto_recorded({"overall_health_score": 80})
    assert metrics == {"overall_health_score": 80}


@pytest.mark.parametrize(("before", "now"), [
    ({}, KNOWN), (KNOWN, {}), ({}, {}), ({"score_scale": "activity_0_100"}, KNOWN),
])
async def test_scores_not_both_on_the_known_scale_have_no_row(client, before, now):  # noqa: F811
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cto", ("2026-10", {"overall_health_score": 80, "infra_waste_pct": 0.1, **before}))
    data = (await delta(client, headers, "cto", {"overall_health_score": 4, "infra_waste_pct": 0.2, **now}))["data"]
    assert [d["metric"] for d in data["deltas"]] == ["infra_waste_pct"]     # the other figures are still compared
    assert data["flags"] == ["infra_waste_pct: +100.0%"]


async def test_two_scores_on_the_known_scale_are_compared(client):  # noqa: F811
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cto", ("2026-10", {"cto_summary": {"overall_health_score": 4, **KNOWN}}))
    [row] = (await delta(client, headers, "cto", {"overall_health_score": 6, **KNOWN}))["data"]["deltas"]
    assert (row["metric"], row["abs_change"], row["is_positive"]) == ("overall_health_score", 2, False)


async def test_the_scale_is_the_one_beside_the_figure_that_is_read(client):  # noqa: F811
    headers, _, _ = await kullanici(client, "a@a.com")
    two = {"github": {"overall_health_score": 80}, "cto_summary": {"overall_health_score": 4, **KNOWN}}
    await record(client, headers, "cto", ("2026-10", two))
    assert (await delta(client, headers, "cto", {"overall_health_score": 6, **KNOWN}))["data"]["deltas"] == []


async def test_a_trend_leaves_out_the_scores_of_unknown_scale(client):  # noqa: F811
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "cto", ("2026-06", {"overall_health_score": 80}),
                 *((f"2026-{m:02}", {"overall_health_score": v, **KNOWN}) for m, v in ((7, 3), (8, 4))))
    assert await trends(client, headers, "cto") == {}       # two known scores are not a trend
    await record(client, headers, "cto", ("2026-09", {"overall_health_score": 5, **KNOWN}))
    assert (await trends(client, headers, "cto"))["overall_health_score"]["values"] == [3, 4, 5]


async def test_another_agents_score_of_the_same_name_needs_no_label(client):  # noqa: F811
    headers, _, _ = await kullanici(client, "a@a.com")
    await record(client, headers, "compliance", *((f"2026-0{m}", {"overall_health_score": m * 10}) for m in (6, 7, 8)))
    assert "overall_health_score" in await trends(client, headers, "compliance", metrics=["overall_health_score"])
