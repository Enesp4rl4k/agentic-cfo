"""SWOT over a company's stored agent results.

Finance is read from the stored report as `/swot/from-job` reads it (ratios and the runway, no amounts); the other
domains are condensed the way the CEO pipeline condenses them, and risk and compliance are read as stored.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG, CEOState
from app.agents.ceo.swot_agent import financial_from_report, run_swot_agent
from app.agents.ceo.synthesis_agent import (
    _condense_hr_summary,
    _condense_marketing_summary,
    _condense_ops_summary,
    _condense_tech_summary,
)
from app.services.company_context import CompanyContext


async def run_swot_from_results(ctx: CompanyContext, *, use_llm: bool) -> dict[str, Any]:
    """A domain with no stored result has no summary: nothing is said about it."""
    cfo, cto, cmo = ctx.last_cfo_result or {}, ctx.last_cto_result, ctx.last_cmo_result
    coo, chro = ctx.last_coo_result, ctx.last_chro_result
    state: CEOState = {
        "job_id": "swot-from-org",
        "company_name": ctx.company_name,
        "financial_summary": financial_from_report(cfo.get("pnl"), cfo.get("forecast")),
        "tech_summary": _condense_tech_summary(cto) if cto else {},
        "marketing_summary": _condense_marketing_summary(cmo) if cmo else None,
        "ops_summary": _condense_ops_summary(coo) if coo else None,
        "hr_summary": _condense_hr_summary(chro) if chro else None,
        "_risk_result": ctx.last_risk_result or {},
        "_compliance_result": ctx.last_compliance_result or {},
    }
    result = await run_swot_agent(state, replace(DEFAULT_CEO_RUN_CONFIG, use_llm=use_llm))
    return {
        "swot_matrix":  result.patch.get("swot_matrix", {}),
        "swot_summary": result.patch.get("swot_summary", ""),
        "swot_domains": result.patch.get("swot_domains"),
        "confidence":   result.confidence,
        "ok":           result.ok,
    }
