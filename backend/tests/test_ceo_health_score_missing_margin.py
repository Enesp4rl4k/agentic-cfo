"""The CEO health score is not built on a margin nobody computed: 0 stood for it, and the score came out as 60."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.synthesis_agent import _condense_financial_summary
from app.api.ceo import _compute_overall_health, _health_fields
from tests.api_helpers import bellek_istemcisi
from tests.test_ceo_money_units import company_with_report

TECH = {"overall_health_score": 2.0, "score_scale": "risk_0_10"}


def _fin(pnl: dict[str, Any]) -> dict[str, Any]:
    return _condense_financial_summary({"pnl": pnl})  # type: ignore[typeddict-item, arg-type]


@pytest.mark.parametrize("pnl", [
    pytest.param({}, id="no result"),
    pytest.param({"revenue": 100_000_00, "net_margin": None}, id="margin not computed"),
    pytest.param({"revenue": 0, "net_income": -50_000_00, "net_margin": 0.0}, id="no revenue to be a share of"),
])
@pytest.mark.parametrize("tech", [{}, TECH])
def test_no_margin_no_score_and_the_answer_names_it(pnl, tech):
    result = {"financial_summary": _fin(pnl), "tech_summary": tech}
    assert _compute_overall_health(result) is None
    assert _health_fields(result) == {"overall_health_score": None, "overall_health_note": "eksik: net kâr marjı"}


def test_a_measured_zero_margin_still_scores():
    fin = _fin({"revenue": 100_000_00, "net_income": 0, "net_margin": 0.0})
    assert _health_fields({"financial_summary": fin}) == {"overall_health_score": 60.0, "overall_health_note": None}


def test_technology_alone_scores_as_before():
    assert _health_fields({"tech_summary": TECH}) == {"overall_health_score": 80.0, "overall_health_note": None}


async def test_the_route_answers_with_the_note():
    from app.services.company_context import get_company_context, save_company_context

    async with bellek_istemcisi() as client:
        headers, org_id, _ = await company_with_report(client)
        async with client._maker() as db:
            ctx = await get_company_context(org_id, db)
            ctx.last_cfo_result["pnl"].update(net_margin=None)
            await save_company_context(ctx, db)
        r = await client.post("/api/v1/ceo/synthesize", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["overall_health_score"] is None and data["overall_health_note"] == "eksik: net kâr marjı"
