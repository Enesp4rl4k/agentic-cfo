"""The CEO routes answer the SWOT their pipeline built, with the domains it actually judged.

`swot_matrix` was not declared on `CEOState`, so the graph dropped it between nodes, and no route sent it.
"""
from __future__ import annotations

from dataclasses import replace

import pytest_asyncio

from app.agents.ceo.orchestrator import run_ceo_pipeline
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.swot_agent import assessed_domains
from tests.api_helpers import bellek_istemcisi, kullanici

TRANSACTIONS = [
    {"amount_cents": 100_000_00, "type": "revenue", "date": "2026-05-04"},
    {"amount_cents": 40_000_00, "type": "expense", "date": "2026-05-20"},
    {"amount_cents": 100_000_00, "type": "revenue", "date": "2026-06-04"},
    {"amount_cents": 40_000_00, "type": "expense", "date": "2026-06-20"},
]


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def test_the_pipeline_keeps_the_swot_it_built():
    result = await run_ceo_pipeline(
        job_id="j", cfo_transactions=TRANSACTIONS, run_config=replace(DEFAULT_CEO_RUN_CONFIG, use_llm=False),
    )
    assert any(result["swot_matrix"].values())
    assert result["swot_domains"] == ["cfo"]


async def test_analyze_answers_the_swot(client):
    headers, _, _ = await kullanici(client, "a@a.com")
    r = await client.post("/api/v1/ceo/analyze", json={"transactions": TRANSACTIONS}, headers=headers)
    data = r.json()["data"]
    assert data["swot"]["strengths"][0]["text"].startswith("Güçlü net kâr marjı")
    assert data["swot_domains"] == ["cfo"]


def test_a_domain_is_judged_only_on_a_figure_the_rules_read():
    nothing = assessed_domains(
        {"net_margin": 0, "figures_not_computed": ["net_margin"], "cash_runway_months": None},
        {"overall_health_score": None, "debt_score": 0, "figures_not_computed": ["debt_score"]},
        {"overall_roas": 0.0, "churn_rate": 0.0}, {"total_headcount": 5}, {"sla_breach_rate": 0.1},
    )
    assert nothing == []
    everything = assessed_domains(
        {"net_margin": 0.0, "cash_runway_months": None}, {"overall_health_score": 0.0, "score_scale": "risk_0_10"},
        {"overall_roas": 2.0}, {"annual_turnover_rate": 0.0}, {"sla_compliance": 0.9},
    )
    assert everything == ["cfo", "cto", "cmo", "chro", "coo"]
