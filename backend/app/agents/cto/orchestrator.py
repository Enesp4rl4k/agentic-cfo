"""
CTO Orchestrator — LangGraph StateGraph.

Pipeline:
  START
  → infra          (non-fatal: no billing data → skip)
  → tech_debt      (non-fatal: no git log → skip)
  → incidents      (non-fatal: no incident data → skip)
  → velocity       (non-fatal: no sprint data → skip)
  → cto_summary    (always runs — synthesizes all available signals)
  → END

  hold_for_review  (terminal if confidence < 0.80 on any node)

All nodes are non-fatal: missing data → skip gracefully.
At least one data source required to produce a meaningful summary.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph

from app.agents.cto.incident_agent import run_incident_agent
from app.agents.cto.infra_agent import run_infra_agent
from app.agents.cto.state import (
    CTO_ROUTE_HOLD,
    CTO_ROUTE_SUMMARY,
    DEFAULT_CTO_RUN_CONFIG,
    CTORunConfig,
    CTOState,
    CTOStepLog,
)
from app.agents.cto.tech_debt_agent import run_tech_debt_agent
from app.agents.cto.velocity_agent import run_velocity_agent
from app.services.cloud_waste import waste_amount
from app.services.runway_claims import enforce
from app.services.runway_display import view_from_fin
from app.services.tech_risk import CTO_SCALE, SCALE_KEY
from app.services.velocity_trend import known_trend

logger = logging.getLogger(__name__)


def cfo_runway_line(cfo_sum: dict[str, Any]) -> str:
    """The CFO's runway for the CTO narrative. The summary carries a runway only when it is KNOWN
    (`runway_display`); the class and its word are the service's."""
    view = view_from_fin({"cash_runway_months": cfo_sum["runway_months"], "runway_basis": "known", "runway_proven": True})
    tail = (
        f" — {view.label}: Teknik borç yatırımlarını ertelemek gerekebilir" if view.level
        else " — izlemede" if view.watch else ""
    )
    return f"Nakit Ömrü (CFO): {view.months:.1f} ay{tail}"


# ── Helper ─────────────────────────────────────────────────────────────────────

def _append_log(state: CTOState, log: CTOStepLog) -> dict[str, Any]:
    existing = list(state.get("logs") or [])
    existing.append(log)
    min_conf = state.get("min_confidence", 1.0)
    if log.confidence is not None:
        min_conf = min(min_conf, log.confidence)
    return {"logs": existing, "min_confidence": min_conf}


def _run_config(config: Mapping[str, Any]) -> CTORunConfig:
    return config.get("configurable", {}).get("cto_run_config", DEFAULT_CTO_RUN_CONFIG)


# ── Node builders ──────────────────────────────────────────────────────────────

async def node_infra(state: CTOState, config: RunnableConfig) -> CTOState:
    result = await run_infra_agent(state, _run_config(config))
    patch = _append_log(state, CTOStepLog(
        step="infra", ok=result.ok, detail=result.detail, confidence=result.confidence
    ))
    patch.update(result.patch)
    if result.needs_review:
        patch["awaiting_review"] = True
    return {**state, **patch}  # type: ignore[return-value]


async def node_tech_debt(state: CTOState, config: RunnableConfig) -> CTOState:
    result = await run_tech_debt_agent(state, _run_config(config))
    patch = _append_log(state, CTOStepLog(
        step="tech_debt", ok=result.ok, detail=result.detail, confidence=result.confidence
    ))
    patch.update(result.patch)
    if result.needs_review:
        patch["awaiting_review"] = True
    return {**state, **patch}  # type: ignore[return-value]


async def node_incidents(state: CTOState, config: RunnableConfig) -> CTOState:
    result = await run_incident_agent(state, _run_config(config))
    patch = _append_log(state, CTOStepLog(
        step="incidents", ok=result.ok, detail=result.detail, confidence=result.confidence
    ))
    patch.update(result.patch)
    if result.needs_review:
        patch["awaiting_review"] = True
    return {**state, **patch}  # type: ignore[return-value]


async def node_velocity(state: CTOState, config: RunnableConfig) -> CTOState:
    result = await run_velocity_agent(state, _run_config(config))
    patch = _append_log(state, CTOStepLog(
        step="velocity", ok=result.ok, detail=result.detail, confidence=result.confidence
    ))
    patch.update(result.patch)
    if result.needs_review:
        patch["awaiting_review"] = True
    return {**state, **patch}  # type: ignore[return-value]


_TREND_PENALTY = {"down": 3.0, "flat": 1.0, "up": 0.0}


def _missing_inputs(state: CTOState) -> list[str]:
    """The parts of the score nobody measured: a whole component, or one figure of a component that is there."""
    figures = {"infra": ("mom_change_pct", "infra_mom"), "tech_debt": None,
               "incidents": ("mttr_hours", "mttr"), "velocity": ("velocity_trend", "velocity_trend")}
    missing = []
    for component, figure in figures.items():
        section: dict[str, Any] = state.get(component) or {}  # type: ignore[assignment]
        if not section:
            missing.append(component)
        elif figure and (known_trend(section) if component == "velocity" else section.get(figure[0])) is None:
            missing.append(figure[1])
    return missing


async def node_cto_summary(state: CTOState, config: RunnableConfig) -> CTOState:
    """
    CTO Summary node — synthesizes all available agent outputs into a
    holistic tech health score and top-risk list.
    """
    from app.platform.model_gateway import complete_text
    infra     = state.get("infra") or {}
    tech_debt = state.get("tech_debt") or {}
    incidents = state.get("incidents") or {}
    velocity  = state.get("velocity") or {}

    # ── Component health scores (0-10, higher = worse) ────────────────────────
    scores: dict[str, float] = {}
    top_risks: list[dict[str, str]] = []

    if infra:
        mom = infra.get("mom_change_pct")
        waste_pct = (
            infra["waste_estimate_cents"] / infra["total_cost_cents"] * 100
            if infra.get("total_cost_cents") else 0
        )
        # The monthly change and the waste each count up to the whole scale. Without a change (one month of bills) the
        # waste stands for both: it counts double, so the unknown half neither helps nor hurts.
        infra_score = min(10.0, waste_pct / 5 * 2 if mom is None else max(0, mom) / 10 + waste_pct / 5)
        scores["infra"] = round(infra_score, 1)
        for alert in infra.get("alerts") or []:
            if alert["level"] in ("critical", "warning"):
                top_risks.append({"domain": "Infrastructure", "severity": alert["level"], "message": alert["message"]})

    if tech_debt:
        scores["tech_debt"] = tech_debt.get("debt_score", 0)
        if tech_debt.get("debt_score", 0) >= 6:
            top_risks.append({
                "domain": "Tech Debt",
                "severity": "high" if tech_debt["debt_score"] >= 7 else "medium",
                "message": f"Debt score {tech_debt['debt_score']:.1f}/10 — {len(tech_debt.get('hotspot_files',[]))} hotspot files detected",
            })

    if incidents:
        # Recovery time and breaches both come from the closing times. With none known there is nothing to score:
        # the average is over the other components and the summary names what was missing.
        mttr = incidents.get("mttr_hours")
        if mttr is not None:
            scores["incidents"] = round(min(10.0, mttr / 2 + (incidents.get("sla_breach_pct") or 0) / 10), 1)
        for alert in incidents.get("alerts") or []:
            if alert["level"] in ("critical", "warning"):
                top_risks.append({"domain": "Reliability", "severity": alert["level"], "message": alert["message"]})

    if velocity:
        pred = velocity.get("predictability_score", 1.0)
        # Predictability gives up to 5 points and the trend up to 3. Without a trend the first part fills the same 8.
        trend_penalty = _TREND_PENALTY.get(known_trend(velocity) or "")
        velocity_score = (1 - pred) * 8 if trend_penalty is None else (1 - pred) * 5 + trend_penalty
        scores["velocity"] = round(velocity_score, 1)
        for alert in velocity.get("alerts") or []:
            if alert["level"] in ("critical", "warning"):
                top_risks.append({"domain": "Engineering Velocity", "severity": alert["level"], "message": alert["message"]})

    # 0-10, higher = worse. None when no component parsed — 0.0 read as
    # "optimal" (plan v6 §S0).
    overall_health: float | None = (
        round(sum(scores.values()) / len(scores), 1) if scores else None
    )
    top_risks.sort(key=lambda r: 0 if r["severity"] == "critical" else 1)

    # ── Quick wins (Türkçe) ───────────────────────────────────────────────────
    quick_wins: list[dict[str, str]] = []
    if infra.get("waste_estimate_cents", 0) > 0:
        waste, waste_is = waste_amount(infra)
        quick_wins.append({
            "action": "Non-production bulut ortamlarını rightsize et",
            "estimated_impact": f"Tasarruf {waste/100:,.0f} ({waste_is}; test/geliştirme ortamı maliyetinin payı)",
            "effort": "düşük",
        })
    if tech_debt.get("refactor_priorities"):
        priority = tech_debt["refactor_priorities"][0]
        quick_wins.append({
            "action": f"Hotspot refactoring: {priority['area']}",
            "estimated_impact": "Bu bileşen için değişiklik başarısızlık oranını azalt",
            "effort": f"~{priority.get('estimated_days', 3)} gün",
        })
    if incidents.get("trend") == "degrading":
        quick_wins.append({
            "action": "En sık olay yaşanan 3 servis için post-mortem yap",
            "estimated_impact": "Olay sıklığını azalt",
            "effort": "orta",
        })

    # ── LLM narrative (Türkçe + actionable) ──────────────────────────────────
    try:
        risks_text = "\n".join(
            f"- [{r['severity'].upper()}] {r['domain']}: {r['message']}"
            for r in top_risks[:5]
        ) or "Kritik risk tespit edilmedi."
        scores_text = " | ".join(f"{k}: {v}/10" for k, v in scores.items())

        # S2-1: Cross-domain context (CFO + CHRO) enrichment for CTO narrative
        cross_context_lines: list[str] = []
        cfo_sum = state.get("__cfo_summary") or {}
        chro_sum = state.get("__chro_summary") or {}

        if cfo_sum.get("runway_months") is not None:
            cross_context_lines.append(cfo_runway_line(cfo_sum))
        if cfo_sum.get("critical_anomalies"):
            cross_context_lines.append(
                f"CFO Kritik Anomali: {cfo_sum['critical_anomalies']} adet — altyapı kaynaklı olabilir"
            )
        if chro_sum.get("turnover_rate") is not None:
            turnover = chro_sum["turnover_rate"]
            if turnover > 0.15:
                cross_context_lines.append(
                    f"İşten Ayrılma Oranı (CHRO): %{turnover*100:.0f} — mühendis kadrosu riski"
                )
        if chro_sum.get("headcount_change") is not None:
            cross_context_lines.append(
                f"Kadro Değişimi (CHRO): {chro_sum['headcount_change']:+d} kişi"
            )

        cross_context_block = (
            "\n\nÇapraz Domain Bağlamı (CFO/CHRO):\n" + "\n".join(f"- {l}" for l in cross_context_lines)
            if cross_context_lines else ""
        )

        narrative_raw = (await complete_text(
            task="short_narrative",
            system_prompt=(
                "Sen deneyimli bir CTO'sun. Aşağıdaki teknoloji sağlık verilerini analiz et ve "
                "Türkçe olarak kısa bir yönetici özeti yaz. "
                "Yanıt şu yapıda olsun:\n"
                "1. Genel teknoloji sağlık durumunun 1-2 cümlelik değerlendirmesi (skor odaklı)\n"
                "2. En kritik 1-2 risk (altyapı, teknik borç veya olay)\n"
                "3. CFO/CHRO bağlamını göz önüne alarak yapılması gereken 2-3 somut eylem\n"
                "Teknik jargonu azalt, CEO'nun anlayacağı dilde yaz."
            ),
            prompt=(
                f"Genel Teknoloji Risk Skoru (0 iyi, 10 kötü): {_score_text(overall_health)}\n"
                f"Bileşen Skorları: {scores_text}\n\n"
                f"Önemli Riskler:\n{risks_text}"
                f"{cross_context_block}"
            ),
            max_tokens=800,
        )).strip()
        # The only runway the prompt carried is the CFO's (known); the text may state that one and no other.
        cfo_runway = state.get("__cfo_summary") or {}
        views = [view_from_fin({"cash_runway_months": cfo_runway["runway_months"], "runway_basis": "known",
                                "runway_proven": True})] if cfo_runway.get("runway_months") is not None else []
        narrative = enforce(narrative_raw, views, measured=views[0] if views else None)
    except Exception as exc:
        logger.warning("CTO summary narrative failed: %s", exc)
        narrative = (
            f"Teknoloji risk skoru: {_score_text(overall_health)}. "
            f"{len(scores)} alanda {len(top_risks)} risk tespit edildi."
        )

    summary = {
        "overall_health_score": overall_health,
        SCALE_KEY: CTO_SCALE,
        "component_scores": scores,
        "missing_inputs": _missing_inputs(state),
        "top_risks": top_risks[:8],
        "quick_wins": quick_wins[:5],
        "narrative": narrative,
    }

    patch = _append_log(state, CTOStepLog(
        step="cto_summary", ok=True,
        detail=f"Health score: {_score_text(overall_health)}, risks: {len(top_risks)}, quick wins: {len(quick_wins)}",
        confidence=0.90,
    ))
    patch["cto_summary"] = summary
    return {**state, **patch}  # type: ignore[return-value]


async def node_hold_for_review(state: CTOState, config: RunnableConfig) -> CTOState:
    patch = _append_log(state, CTOStepLog(
        step="review_gate",
        ok=True,
        detail=(
            f"Held for review — confidence={state.get('min_confidence', 0):.2f}, "
            f"awaiting_review={state.get('awaiting_review')}"
        ),
    ))
    patch["awaiting_review"] = True
    return {**state, **patch}  # type: ignore[return-value]


# ── Routing ────────────────────────────────────────────────────────────────────

def route_after_velocity(state: CTOState) -> str:
    """After all data agents, check if review is needed before summary."""
    if state.get("awaiting_review"):
        cfg = DEFAULT_CTO_RUN_CONFIG
        if cfg.require_review:
            return CTO_ROUTE_HOLD
    if (state.get("min_confidence") or 1.0) < 0.80:
        return CTO_ROUTE_HOLD
    return CTO_ROUTE_SUMMARY


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_cto_graph() -> StateGraph:
    graph = StateGraph(CTOState)

    graph.add_node("infra_agent",     node_infra)
    graph.add_node("debt_agent",      node_tech_debt)
    graph.add_node("incidents_agent", node_incidents)
    graph.add_node("velocity_agent",  node_velocity)
    graph.add_node("summary_agent",   node_cto_summary)
    graph.add_node("hold_agent",      node_hold_for_review)

    graph.set_entry_point("infra_agent")

    # All data agents are non-fatal → linear pipeline
    graph.add_edge("infra_agent",     "debt_agent")
    graph.add_edge("debt_agent",      "incidents_agent")
    graph.add_edge("incidents_agent", "velocity_agent")

    # After velocity → review gate OR summary
    graph.add_conditional_edges(
        "velocity_agent",
        route_after_velocity,
        {
            CTO_ROUTE_SUMMARY: "summary_agent",
            CTO_ROUTE_HOLD:    "hold_agent",
        },
    )

    graph.add_edge("summary_agent", END)
    graph.add_edge("hold_agent",    END)

    return graph


# Compiled graph — reused across requests
cto_graph = build_cto_graph().compile()


# ── Public entry point ─────────────────────────────────────────────────────────

async def run_cto_pipeline(
    job_id: str,
    cloud_billing_csv: str | None = None,
    git_log_text: str | None = None,
    incident_csv: str | None = None,
    sprint_csv: str | None = None,
    company_name: str | None = None,
    run_config: CTORunConfig | None = None,
    # S2-1: Cross-domain context
    org_id: str | None = None,
    cfo_context: dict | None = None,    # CFO cashflow, runway
    chro_context: dict | None = None,   # Headcount, attrition
) -> CTOState:
    """
    Run the full CTO analysis pipeline.

    S2-1: org_id + cfo_context + chro_context allow cross-domain enrichment.
    When CFO data is available (runway, cashflow), the CTO summary gains
    financial context: "Runway 4 ay → teknik borç azaltma önceliklendirilmeli".

    At least one data source required; others are optional.
    All agents gracefully skip when their input is absent.

    Returns final CTOState — caller persists to DB.
    """
    # S2-1: Load cross-domain context from CompanyContext if org_id available
    enriched_cfo = cfo_context
    enriched_chro = chro_context
    if org_id and not enriched_cfo:
        try:
            from app.services.agent_context_bridge import enrich_state
            bridge_result = await enrich_state("cto", {}, org_id=org_id)
            enriched_cfo = bridge_result.get("__cfo_summary")
            enriched_chro = bridge_result.get("__chro_summary")
        except Exception as exc:
            logger.debug("CTO context bridge failed (non-fatal): %s", exc)

    cfg = run_config or DEFAULT_CTO_RUN_CONFIG
    initial_state: CTOState = {
        "job_id": job_id,
        "company_name": company_name,
        "cloud_billing_csv": cloud_billing_csv,
        "git_log_text": git_log_text,
        "incident_csv": incident_csv,
        "sprint_csv": sprint_csv,
        "logs": [],
        "min_confidence": 1.0,
        "awaiting_review": False,
        "halted": False,
        "error": None,
        # S2-1: Cross-domain context (injected into summary LLM prompt)
        "__cfo_summary":  enriched_cfo,
        "__chro_summary": enriched_chro,
    }

    result: CTOState = await cto_graph.ainvoke(
        initial_state,
        config={"configurable": {"cto_run_config": cfg}},
    )

    logger.info(
        "CTO pipeline finished: job=%s health=%s awaiting_review=%s",
        job_id,
        (result.get("cto_summary") or {}).get("overall_health_score", 0),
        result.get("awaiting_review"),
    )
    return result


def _score_text(score: float | None) -> str:
    """"3.5/10", or "ölçülmedi" when no component parsed (plan v6 §S0)."""
    return "ölçülmedi" if score is None else f"{score}/10"
