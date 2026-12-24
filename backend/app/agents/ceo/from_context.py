"""The CEO synthesis over a company's stored agent results: no pipeline is run again.

`/ceo/synthesize` and the auto-chain both read the company context and write the same result, so both take their state,
their steps and the stored shape from here.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

from langchain_core.runnables import RunnableConfig

from app.agents.ceo.orchestrator import (
    node_board_deck,
    node_condense_summaries,
    node_strategic_priorities,
    node_synthesis,
)
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG, CEOState
from app.agents.ceo.swot_agent import run_swot_agent
from app.services.company_context import CompanyContext
from app.services.report_units import StoredCfoReport, stored_report_to_kurus

_AGENTS = ("cfo", "cto", "cmo", "coo", "chro", "risk", "audit")


def agents_used(ctx: CompanyContext) -> list[str]:
    return [a for a in _AGENTS if getattr(ctx, f"last_{a}_result", None) is not None]


def state_from_context(ctx: CompanyContext, *, job_id: str, min_confidence: float) -> CEOState:
    """What the pipelines would have left in the state. The stored CFO report is lira; the state is kuruş."""
    return {
        "job_id": job_id,
        "company_name": ctx.company_name,
        "logs": [],
        "min_confidence": min_confidence,
        "awaiting_review": False,
        "_cfo_result":        stored_report_to_kurus(StoredCfoReport(ctx.last_cfo_result or {})),
        "_cto_result":        ctx.last_cto_result or {},
        "_cmo_result":        ctx.last_cmo_result or {},
        "_coo_result":        ctx.last_coo_result or {},
        "_chro_result":       ctx.last_chro_result or {},
        "_risk_result":       ctx.last_risk_result or {},
        "_audit_result":      ctx.last_audit_result or {},
        "_compliance_result": ctx.last_compliance_result or {},
    }


async def synthesize_from_context(ctx: CompanyContext, *, job_id: str, min_confidence: float = 1.0) -> CEOState:
    config: RunnableConfig = {"configurable": {"ceo_run_config": DEFAULT_CEO_RUN_CONFIG}}
    state = state_from_context(ctx, job_id=job_id, min_confidence=min_confidence)
    state = await node_condense_summaries(state, config)
    state = await node_synthesis(state, config)
    state = await node_strategic_priorities(state, config)
    # Rules only, so no company figure goes to a language model for it. Its confidence counts items, not how well
    # they were measured, so it stays out of the run's confidence: a short SWOT must not hold the synthesis.
    swot = await run_swot_agent(state, replace(DEFAULT_CEO_RUN_CONFIG, use_llm=False))
    state = cast(CEOState, {**state, **swot.patch})
    return await node_board_deck(state, config)


def result_of(state: CEOState) -> dict[str, Any]:
    """What the CEO page reads, from the route's answer and from the company context alike."""
    return {
        "financial_summary":    state.get("financial_summary"),
        "tech_summary":         state.get("tech_summary"),
        "marketing_summary":    state.get("marketing_summary"),
        "ops_summary":          state.get("ops_summary"),
        "hr_summary":           state.get("hr_summary"),
        "cross_risks":          state.get("cross_risks") or [],
        "strategic_priorities": state.get("strategic_priorities") or [],
        "swot":                 state.get("swot_matrix"),
        "swot_domains":         state.get("swot_domains"),
        "board_deck":           state.get("board_deck"),
    }
