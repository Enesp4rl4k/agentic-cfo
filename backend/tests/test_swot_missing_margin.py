"""A margin nobody computed is not a margin of 0 %: the SWOT says nothing of it and does not list finance as judged."""
from __future__ import annotations

import pytest

from app.agents.ceo.swot_agent import assessed_domains, financial_from_report
from app.agents.ceo.swot_from_results import run_swot_from_results
from app.services.company_context import CompanyContext


@pytest.mark.parametrize("pnl", [
    {"revenue": 1_000_000},                        # the report has no margin
    {"revenue": 1_000_000, "net_margin": None},    # it says it was not computed
    {"revenue": 0, "net_margin": 0.0},             # a share of no income: the running pipeline writes 0.0
])
def test_a_missing_margin_is_missing(pnl):
    fin = financial_from_report(pnl, {})
    assert fin["net_margin"] is None
    assert assessed_domains(fin, {}, None, None, None) == []


def test_a_real_zero_margin_is_a_measured_margin():
    fin = financial_from_report({"revenue": 1_000_000, "net_margin": 0.0}, {})
    assert fin["net_margin"] == 0.0
    assert assessed_domains(fin, {}, None, None, None) == ["cfo"]


async def test_the_company_swot_does_not_claim_to_have_judged_finance():
    ctx = CompanyContext(org_id="o", last_cfo_result={"pnl": {"revenue": 1_000_000, "opex": {"rent": 5}}})
    result = await run_swot_from_results(ctx, use_llm=False)
    assert result["swot_domains"] == []
    assert not any(result["swot_matrix"].values())
