"""A people or compliance score nobody measured stays missing in the CEO's condensed summaries: never 0, the worst one.

And what reads those summaries neither fails on the gap nor takes it (or a score of unknown scale) for a measurement.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.agents.ceo.board_deck_agent import run_board_deck_agent
from app.agents.ceo.from_context import result_of, synthesize_from_context
from app.agents.ceo.okr_agent import run_okr_agent
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.strategic_priorities_agent import run_strategic_priorities_agent
from app.agents.ceo.swot_agent import run_swot_agent
from app.agents.ceo.synthesis_agent import (
    _condense_compliance_summary,
    _condense_hr_summary,
    _condense_tech_summary,
    run_synthesis_agent,
)
from app.services.company_context import CompanyContext
from app.services.cross_risk_coverage import assessed_cross_risks
from app.services.hr_health import HR_SCALE, hr_health
from app.services.tech_risk import CTO_SCALE, SCALE_KEY
from app.services.unified_report import build_unified_report

NO_LLM = replace(DEFAULT_CEO_RUN_CONFIG, use_llm=False)
FIN = {"net_margin": 0.2, "revenue_cents": 1_000, "net_income_cents": 10, "cash_runway_months": 24.0}
BAD_OPS = {"overall_ops_score": 9.0}


def chro(score: Any, *, fte: float | None = None, **label: str) -> dict[str, Any]:
    return {"headcount": {"total_headcount": 5, "total_fte": fte}, "chro_summary": {"chro_health_score": score, **label}}


# ── The two condensers ───────────────────────────────────────────────────────

@pytest.mark.parametrize("stored", [
    pytest.param({"headcount": {"total_headcount": 5}}, id="no summary"),
    pytest.param(chro(None, **{SCALE_KEY: HR_SCALE}), id="labelled, no score"),
    pytest.param(chro(8.0), id="unknown direction"),
])
def test_a_missing_people_score_is_not_the_worst_one(stored: dict[str, Any]) -> None:
    hr = _condense_hr_summary(stored)
    assert hr["chro_health_score"] is None and hr[SCALE_KEY] is None
    assert hr["total_headcount"] == 5


@pytest.mark.parametrize("stored", [chro(8.0, **{SCALE_KEY: HR_SCALE}), chro(8.0, fte=4.5)])
def test_a_known_people_score_travels_with_its_scale(stored: dict[str, Any]) -> None:
    hr = _condense_hr_summary(stored)
    assert (hr["chro_health_score"], hr[SCALE_KEY]) == (8.0, HR_SCALE)
    assert hr_health({"chro_summary": hr}) == 8.0   # the condensed record is readable by the same reader


@pytest.mark.parametrize("stored", [{}, {"compliance_summary": {"narrative": "x"}},
                                    {"compliance_summary": {"overall_health_score": None}}])
def test_a_missing_compliance_score_is_not_the_worst_one(stored: dict[str, Any]) -> None:
    assert _condense_compliance_summary(stored)["overall_health_score"] is None


def test_a_measured_compliance_zero_stays_zero() -> None:
    assert _condense_compliance_summary({"compliance_summary": {"overall_health_score": 0.0}})["overall_health_score"] == 0.0


# ── What reads them ──────────────────────────────────────────────────────────

def state(compliance_score: float | None) -> dict[str, Any]:
    stored = {} if compliance_score is None else {"compliance_summary": {"overall_health_score": compliance_score}}
    return {
        "job_id": "j", "period": "2026-06", "financial_summary": FIN, "ops_summary": BAD_OPS,
        "hr_summary": _condense_hr_summary({}), "compliance_summary": _condense_compliance_summary(stored),
    }


@pytest.mark.parametrize(("score", "fires"), [(None, False), (0.0, True), (59.0, True), (60.0, False)])
async def test_the_compliance_below_60_rule_needs_a_measured_score(score: float | None, fires: bool) -> None:
    result = await run_synthesis_agent(state(score), NO_LLM)  # type: ignore[arg-type]
    assert result.ok, result.detail
    assert ("cross-compliance-ops-risk" in [r["risk_id"] for r in result.patch["cross_risks"]]) is fires


async def test_every_ceo_step_runs_on_missing_scores_and_shows_none(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.platform import model_gateway

    async def fake(**_: Any) -> str:
        return "metin"

    monkeypatch.setattr(model_gateway, "complete_text", fake)
    given: Any = {**state(None), "cross_risks": []}
    for step in (run_strategic_priorities_agent, run_swot_agent, run_board_deck_agent):
        result = await step(given, NO_LLM)
        assert result.ok, result.detail
        given = {**given, **result.patch}
    assert not {"chro", "compliance"} & set(given["swot_domains"])
    assert not [i for items in given["swot_matrix"].values() for i in items if i["domain"] in ("chro", "compliance")]
    assert (await run_okr_agent(given, {}))["logs"][-1].ok  # type: ignore[arg-type]


async def test_the_stored_ceo_result_carries_no_invented_people_score() -> None:
    ctx = CompanyContext(org_id="o", last_cfo_result={"pnl": {"revenue": 10.0, "net_margin": 0.2}},
                         last_chro_result=chro(8.0))
    assert result_of(await synthesize_from_context(ctx, job_id="j"))["hr_summary"]["chro_health_score"] is None


# ── "No risk found" needs a domain somebody measured ─────────────────────────

def beside_finance(**summary: Any) -> list[dict[str, Any]] | None:
    return assessed_cross_risks({"financial_summary": FIN, "cross_risks": [], **summary})


def test_a_condensed_summary_without_a_score_is_not_an_assessment() -> None:
    assert beside_finance(compliance_summary=_condense_compliance_summary({})) is None
    measured = _condense_compliance_summary({"compliance_summary": {"overall_health_score": 0.0}})
    assert beside_finance(compliance_summary=measured) == []


@pytest.mark.parametrize("score", [80, 8.5, 0])
def test_a_technology_score_of_unknown_scale_is_not_an_assessment(score: float) -> None:
    tech = _condense_tech_summary({"cto_summary": {"overall_health_score": score}})
    assert beside_finance(tech_summary=tech) is None
    report = build_unified_report({"last_ceo_result": {"financial_summary": FIN, "tech_summary": tech, "cross_risks": []}})
    assert report["executive_summary"]["cross_risk_count"] is None


@pytest.mark.parametrize("known_by", [{SCALE_KEY: CTO_SCALE}, {"component_scores": {"infra": 0.0}}])
def test_a_technology_score_of_known_scale_is_an_assessment(known_by: dict[str, Any]) -> None:
    tech = _condense_tech_summary({"cto_summary": {"overall_health_score": 0.0, **known_by}})
    assert beside_finance(tech_summary=tech) == []


@pytest.mark.parametrize("key", ["compliance_summary", "ops_summary", "marketing_summary", "risk_summary",
                                 "audit_summary_condensed"])
def test_a_summary_that_lacks_its_score_is_not_an_assessment(key: str) -> None:
    assert beside_finance(**{key: {"narrative": "x"}}) is None
