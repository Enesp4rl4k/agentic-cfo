"""
CEO Agent kernel types.

CEO is the meta-orchestrator: it runs CFO + CTO pipelines in parallel,
then synthesizes their outputs into cross-domain insights.

CEO's unique value:
  CFO says "cash runway 4 months"
  CTO says "infra costs 40% above benchmark"
  CEO synthesizes: "optimize infra → save ₺X → extend runway by 2 months"

CEOState carries:
  - financial_summary: condensed CFO pipeline output
  - tech_summary:      condensed CTO pipeline output
  - cross_risks:       correlated risks across domains
  - strategic_priorities: ranked action list
  - board_deck:        executive presentation data
  - okr_status:        OKR tracking (optional)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict

from app.services.report_units import KurusCfo


@dataclass
class CEOStepLog:
    step: str
    ok: bool
    detail: str | None = None
    confidence: float | None = None


class CEOState(TypedDict, total=False):
    # ── Input ─────────────────────────────────────────────────────────────────
    job_id: str
    company_name: str | None
    period: str | None            # e.g. "2024-Q1", "2024-06"

    # ── CFO pipeline output (condensed) ───────────────────────────────────────
    financial_summary: dict[str, Any] | None
    # {
    #   revenue_cents, net_income_cents, net_margin,
    #   cash_runway_months, cash_flow_net_cents,
    #   forecast_base_12m_cents, top_alerts: [{level, message}],
    #   narrative: str
    # }

    # ── CTO pipeline output (condensed) ───────────────────────────────────────
    tech_summary: dict[str, Any] | None
    # {
    #   overall_health_score,
    #   infra_cost_cents, infra_waste_cents,
    #   debt_score, mttr_hours, avg_velocity,
    #   top_risks: [{domain, severity, message}],
    #   narrative: str
    # }

    # ── CMO pipeline output (condensed) ───────────────────────────────────────
    marketing_summary: dict[str, Any] | None
    # {
    #   overall_marketing_score: float | None,  # 0-10 (higher = worse); None = not measured
    #   overall_roas: float,
    #   overall_cac_cents: int,
    #   ltv_cac_ratio: float,
    #   churn_rate: float,
    #   overall_conversion_rate: float,
    #   top_risks: [{domain, severity, message}],
    #   narrative: str
    # }

    # ── Compliance pipeline output (condensed) ────────────────────────────────
    compliance_summary: dict[str, Any] | None
    # {
    #   overall_health_score: float | None,   # 0-100 (higher = better); None = not measured
    #   health_status: str,            # excellent|good|fair|poor|critical
    #   critical_open_violations: int,
    #   open_violations: int,
    #   overdue_violations: int,
    #   remediation_rate: float,
    #   compliance_coverage_pct: float,
    #   non_compliant_requirements: int,
    #   frameworks: [str],
    #   active_policies: int,
    #   top_risks: [{domain, severity, message}],
    #   narrative: str
    # }

    # ── COO pipeline output (condensed) ───────────────────────────────────────
    ops_summary: dict[str, Any] | None
    hr_summary: dict[str, Any] | None     # undeclared, the graph dropped it before the SWOT and the page
    # {
    #   overall_ops_score: float | None,   # 0-10 (higher = worse); None = not measured
    #   operational_efficiency_score: float,  # 0-10 (higher = better)
    #   sla_breach_rate: float,
    #   avg_utilization_rate: float,
    #   process_efficiency_score: float,
    #   top_risks: [{domain, severity, message}],
    #   narrative: str
    # }

    # ── Cross-domain synthesis ────────────────────────────────────────────────
    cross_risks: list[dict[str, Any]]
    # [{
    #   risk_id, title, domains: [cfo|cto],
    #   severity, financial_impact_cents,
    #   financial_impact_basis: str  (what kind of amount and over which period; amounts of different kinds are never added)
    #   tech_impact, recommended_action, urgency: now|30d|90d
    # }]

    # ── Strategic priorities ──────────────────────────────────────────────────
    strategic_priorities: list[dict[str, Any]]
    # [{
    #   rank, title, rationale,
    #   expected_outcome, timeline_weeks,
    #   owner_role: CEO|CFO|CTO|Engineering|Finance,
    #   effort: low|medium|high,
    #   impact: low|medium|high|critical
    # }]

    # ── Board deck ────────────────────────────────────────────────────────────
    board_deck: dict[str, Any] | None
    # {
    #   title, period, executive_summary,
    #   slides: [
    #     {slide_number, title, key_metrics: [...], narrative, chart_type}
    #   ],
    #   one_page_summary: str  (plain text, printable)
    # }

    # ── SWOT ─────────────────────────────────────────────────────────────────
    swot_matrix: dict[str, list[dict[str, Any]]]
    swot_summary: str
    swot_domains: list[str]      # the domains a rule had a measured figure for

    # ── OKR tracking ─────────────────────────────────────────────────────────
    okr_status: dict[str, Any] | None
    # {
    #   objectives: [{title, score, measured, key_results: [{kr, target, actual, status, measured}]}],
    #   company_weighted_okr_score, measured_objectives, total_objectives
    #   (no data: score / progress_pct are null and status is "not_measured" — never 0)
    # }

    # Run control
    logs: list[CEOStepLog]
    min_confidence: float
    awaiting_review: bool
    halted: bool
    error: str | None

    # ── Internal channels ─────────────────────────────────────────────────────
    # LangGraph builds its channels from this TypedDict and silently drops any
    # key not declared here. These were previously written with a
    # `type: ignore[typeddict-unknown-key]`, so every sub-pipeline input and
    # every sub-pipeline result was discarded between nodes and the board deck
    # was always empty. They are private to the graph, not part of the API
    # contract — `run_ceo_pipeline` strips them before returning.
    _cfo_input: dict[str, Any]
    _cto_input: dict[str, Any]
    _cmo_input: dict[str, Any]
    _coo_input: dict[str, Any]
    _chro_input: dict[str, Any]
    _cfo_result: KurusCfo        # kuruş: a stored report (lira) goes through `report_units` first
    _cto_result: dict[str, Any]
    _cmo_result: dict[str, Any]
    _coo_result: dict[str, Any]
    _chro_result: dict[str, Any]
    _risk_result: dict[str, Any]
    _audit_result: dict[str, Any]
    _compliance_result: dict[str, Any]


@dataclass
class CEOSkillResult:
    ok: bool
    patch: dict[str, Any] = field(default_factory=dict)
    confidence: float | None = None
    needs_review: bool = False
    detail: str | None = None


@dataclass
class CEORunConfig:
    dry_run: bool = False
    require_review: bool = False   # CEO is exec-level, auto-proceed by default
    auto_proceed_min_confidence: float = 0.75
    # swot_agent reads this to skip LLM enrichment and use its deterministic
    # fallback narrative. It was read but never declared — the AttributeError
    # only surfaced once the SWOT node actually received data to work on.
    use_llm: bool = True


DEFAULT_CEO_RUN_CONFIG = CEORunConfig()

# Routing constants
CEO_ROUTE_SYNTHESIS   = "synthesis"
CEO_ROUTE_PRIORITIES  = "strategic_priorities"
CEO_ROUTE_BOARD_DECK  = "board_deck"
CEO_ROUTE_HOLD        = "hold_for_review"
CEO_ROUTE_END         = "__end__"
