"""One reader for the people score (`services/hr_health`), and it reads only a record known to hold health.

The field held a risk (10 = worst) and later a health (10 = best) under the same name. A record that does not show
which of the two it holds has no score: it is neither shown nor turned round.
"""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.swot_agent import run_swot_agent
from app.agents.ceo.synthesis_agent import (
    _condense_compliance_summary,
    _condense_hr_summary,
    _detect_cross_risks,
)
from app.agents.chro.orchestrator import run_chro_pipeline
from app.agents.orchestration.cross_domain_hub import CrossDomainHub
from app.services.agent_figures import people_figures
from app.services.chat_role_lines import chro_lines
from app.services.cross_risk_coverage import assessed_cross_risks
from app.services.hr_health import HR_SCALE, hr_health
from app.services.tech_risk import SCALE_KEY
from app.services.unified_report import _build_chro_section
from tests.test_agents.test_chro_pipeline import ATTRITION_CSV, COMPENSATION_CSV, HEADCOUNT_CSV


def chro(score: Any = 8.0, *, headcount: dict[str, Any] | None = None, **label: str) -> dict[str, Any]:
    return {"headcount": headcount, "chro_summary": {"chro_health_score": score, **label}}


LABELLED = chro(**{SCALE_KEY: HR_SCALE})
NEW_UNLABELLED = chro(headcount={"total_headcount": 5, "total_fte": 4.5})
UNKNOWN = [
    pytest.param(chro(headcount={"total_headcount": 5}), id="written before total_fte: a risk"),
    pytest.param(chro(), id="no headcount section"),
    pytest.param(chro(1.0), id="a low score"),
    pytest.param(chro(headcount={"total_headcount": 5, "total_fte": None}), id="an empty total_fte"),
    pytest.param(chro(headcount={"total_fte": 5.0}, **{SCALE_KEY: "risk_0_10"}), id="another scale is stated"),
]


def hub(result: dict[str, Any]) -> float | None:
    parts = CrossDomainHub(domain_results={"chro": result}).run().health_components
    return parts[0]["skor"] if parts else None


async def test_the_pipeline_states_its_scale() -> None:
    result = await run_chro_pipeline(HEADCOUNT_CSV, ATTRITION_CSV, COMPENSATION_CSV)
    assert result["chro_summary"][SCALE_KEY] == HR_SCALE
    assert hr_health(result) == result["chro_summary"]["chro_health_score"]


@pytest.mark.parametrize("stored", [LABELLED, NEW_UNLABELLED, chro(headcount={"total_headcount": 0, "total_fte": 0.0})])
def test_a_known_health_score_is_read_everywhere(stored: dict[str, Any]) -> None:
    assert hr_health(stored) == people_figures(stored).health_score == 8.0
    assert hub(stored) == 80.0
    assert _build_chro_section(stored)["metrics"]["hr_score"] == "8.0/10"
    assert "İK Sağlık Skoru: 8.0/10" in chro_lines(stored)


@pytest.mark.parametrize("stored", UNKNOWN)
def test_a_score_of_unknown_direction_is_missing_everywhere(stored: dict[str, Any]) -> None:
    assert hr_health(stored) is None and people_figures(stored).health_score is None
    assert hub(stored) is None
    assert "/10" not in _build_chro_section(stored)["metrics"]["hr_score"]
    assert not [line for line in chro_lines(stored) if "8.0" in line or "1.0" in line]


@pytest.mark.parametrize("score", [None, "8.0", True])
def test_a_known_scale_without_a_number_has_no_score(score: Any) -> None:
    assert hr_health(chro(score, **{SCALE_KEY: HR_SCALE})) is None


@pytest.mark.parametrize("nothing", [None, {}, {"chro_summary": None}, {"chro_summary": "x", "headcount": []}])
def test_no_record_has_no_score(nothing: Any) -> None:
    assert hr_health(nothing) is None


# ── What reads the CEO's condensed summaries goes on without a score ─────────

FIN = {"net_margin": 0.1, "revenue": 100, "net_income_cents": 10}


async def test_the_ceo_readers_go_on_without_a_people_or_compliance_score() -> None:
    hr = {**_condense_hr_summary({"headcount": {"total_headcount": 5}}), "chro_health_score": None}
    compliance = {**_condense_compliance_summary({}), "overall_health_score": None}
    ops = {"overall_ops_score": 9.0}
    risks = _detect_cross_risks(FIN, {}, ops=ops, compliance=compliance)
    assert not [r for r in risks if "Compliance score" in str(r)]
    # Nobody measured compliance, so beside finance there is nothing a rule could have looked at.
    state = {"financial_summary": FIN, "compliance_summary": compliance, "cross_risks": []}
    assert assessed_cross_risks(state) is None
    swot = await run_swot_agent(
        {"financial_summary": FIN, "hr_summary": hr, "compliance_summary": compliance},  # type: ignore[typeddict-item]
        DEFAULT_CEO_RUN_CONFIG.__class__(**{**DEFAULT_CEO_RUN_CONFIG.__dict__, "use_llm": False}),
    )
    assert swot.ok
