"""The deck, the priorities, the unified report and the prompts read the technology score through `services/tech_risk`.

A labelled score is shown as it is (0 healthiest, 10 worst). A number of unknown scale — GitHub once wrote its 0-100,
higher = better, into this field — is missing data: no figure, no alarm, no arrow, no priority.
"""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.board_deck_agent import run_board_deck_agent
from app.agents.ceo.orchestrator import node_condense_summaries
from app.agents.ceo.state import DEFAULT_CEO_RUN_CONFIG
from app.agents.ceo.strategic_priorities_agent import _build_priorities_from_risks
from app.agents.ceo.swot_from_results import run_swot_from_results
from app.agents.ceo.synthesis_agent import _condense_tech_summary
from app.agents.chat_agent import _build_executive_context
from app.services.chat_role_lines import cto_lines
from app.services.company_context import CompanyContext
from app.services.reasoning_loop import _extract_relevant_data
from app.services.unified_report import build_unified_report

LABEL = {"score_scale": "risk_0_10"}
KNOWN = [pytest.param(LABEL, id="label"), pytest.param({"component_scores": {"infra": 8.5}}, id="stored-before-the-label")]
# Neither says its scale: 80 is a GitHub score, 8.5 and 0 could be either.
UNKNOWN = [80, 8.5, 0]


def cto(score: float, **known_by: Any) -> dict[str, Any]:
    return {"cto_summary": {"overall_health_score": score, **known_by}}


async def deck(tech: dict[str, Any]) -> tuple[dict[str, Any], str, str]:
    """Slide 1's technology metric, slide 1's narrative, the one-pager's line."""
    result = await run_board_deck_agent(
        {"job_id": "j", "period": "2026-06", "tech_summary": tech}, DEFAULT_CEO_RUN_CONFIG)  # type: ignore[typeddict-item]
    assert result.ok, result.detail
    board = result.patch["board_deck"]
    shown = next(m for m in board["slides"][0]["key_metrics"] if m["label"] == "Teknoloji Sağlığı")
    line = next(ln for ln in board["one_page_summary"].splitlines() if "Sağlık Skoru" in ln)
    assert next(m for m in board["slides"][2]["key_metrics"] if m["label"] == "Sağlık Skoru")["value"] == shown["value"]
    return shown, board["slides"][0]["narrative"], line


# ── board deck ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("known_by", KNOWN)
async def test_the_deck_shows_a_score_of_known_scale(known_by):
    shown, narrative, line = await deck(_condense_tech_summary(cto(8.5, **known_by)))
    assert (shown["value"], shown["label_detail"], shown["alert"]) == ("8.5/10", "Kritik (İşletme Riski)", "high")
    assert "8.5/10" in narrative and "8.5/10" in line


@pytest.mark.parametrize("score", UNKNOWN)
async def test_the_deck_does_not_show_a_score_of_unknown_scale(score):
    shown, narrative, line = await deck(_condense_tech_summary(cto(score)))
    assert (shown["value"], shown["label_detail"], shown["alert"], shown["momentum"]) == ("—", "Ölçülmedi", None, None)
    assert "ölçülmedi" in narrative and "ölçülmedi" in line


@pytest.mark.parametrize(("previous", "arrow"), [
    ({"prev_health_score": 6.0, "prev_score_scale": "risk_0_10"}, "↑"),
    ({"prev_health_score": 9.5, "prev_score_scale": "risk_0_10"}, "↓"),
    ({"prev_health_score": 80}, None), ({"prev_health_score": 6.0}, None), ({}, None),
])
async def test_an_arrow_needs_two_scores_of_known_scale(previous, arrow):
    assert (await deck({"overall_health_score": 8.5, **LABEL, **previous}))[0]["momentum"] == arrow


async def test_no_arrow_from_an_unlabelled_score_to_a_labelled_one():
    tech = {"overall_health_score": 80, "prev_health_score": 6.0, "prev_score_scale": "risk_0_10"}
    assert (await deck(tech))[0]["momentum"] is None


# ── strategic priorities ─────────────────────────────────────────────────────

def intervention(tech: dict[str, Any]) -> list[str]:
    return [p["rationale"] for p in _build_priorities_from_risks([], {}, tech)
            if p["title"] == "Technology health intervention"]


def test_only_a_known_high_risk_asks_for_an_intervention():
    assert "8.5/10" in intervention(_condense_tech_summary(cto(8.5, **LABEL)))[0]
    assert intervention(_condense_tech_summary(cto(2.0, **LABEL))) == []
    for score in UNKNOWN:
        assert intervention(_condense_tech_summary(cto(score))) == []


# ── unified report ───────────────────────────────────────────────────────────

def test_the_unified_report_shows_only_a_score_of_known_scale():
    def shown(last_cto: dict[str, Any]) -> str:
        built = build_unified_report({"last_cto_result": last_cto})
        return next(s for s in built["sections"] if s["section"].startswith("CTO"))["metrics"]["health_score"]

    assert shown(cto(8.5, **LABEL)) == "8.5/10"
    assert [shown(cto(score)) for score in UNKNOWN] == ["Veri yok"] * 3


# ── what the models read ─────────────────────────────────────────────────────

DIRECTION = "(0 iyi, 10 kötü): 8.5/10"


@pytest.mark.parametrize("known_by", KNOWN)
def test_the_chat_context_states_the_score_with_its_direction(known_by):
    assert DIRECTION in _build_executive_context(cto_result=cto(8.5, **known_by))
    assert DIRECTION in _build_executive_context(ceo_result={"tech_summary": _condense_tech_summary(cto(8.5, **known_by))})
    assert DIRECTION in "\n".join(cto_lines(cto(8.5, **known_by)))


@pytest.mark.parametrize("score", [*UNKNOWN, None])
def test_the_chat_context_has_no_line_for_a_score_of_unknown_scale(score):
    for said in (_build_executive_context(cto_result=cto(score)),
                 _build_executive_context(ceo_result={"tech_summary": _condense_tech_summary(cto(score))})):
        assert "/10" not in said and "10 kötü" not in said
    assert "Teknoloji Risk Skoru (0 iyi, 10 kötü): Veri yok" in cto_lines(cto(score))   # the role lines name what is missing


def test_the_reasoning_loop_gets_the_direction_and_no_score_of_unknown_scale():
    def technology(last_cto: dict[str, Any]) -> dict[str, Any]:
        return _extract_relevant_data({"_cto_result": last_cto}, "cto")

    assert technology(cto(8.5, **LABEL)) == {"tech_risk_score (0 iyi, 10 kötü)": 8.5}
    assert [technology(cto(score)) for score in UNKNOWN] == [{}] * 3


# ── a CTO summary without a score ────────────────────────────────────────────

NO_SCORE = {"cto_summary": {"velocity_trend": "up"}, "velocity": {"velocity_trend": "up"}}   # a GitHub sync alone


async def test_a_summary_without_a_score_is_not_the_healthiest_one():
    tech = _condense_tech_summary(NO_SCORE)
    assert tech["overall_health_score"] is None
    assert (await deck(tech))[0]["value"] == "—"
    assert intervention(tech) == []


async def test_the_consumers_of_the_condensed_summary_take_a_missing_score():
    state = await node_condense_summaries({"job_id": "j", "_cto_result": NO_SCORE}, {})  # type: ignore[typeddict-item]
    assert state["tech_summary"]["overall_health_score"] is None
    assert "Tech health: N/A |" in state["logs"][-1].detail
    swot = await run_swot_from_results(CompanyContext(org_id="o", last_cto_result=NO_SCORE), use_llm=False)
    assert swot["ok"] and "teknoloji riski" not in str(swot["swot_matrix"])


@pytest.mark.parametrize(("last_cto", "said"), [(cto(8.5, **LABEL), "Tech health: 8.5/10 |"), (cto(80), "Tech health: N/A |")])
async def test_the_step_log_reads_the_same_score(last_cto, said):
    state = await node_condense_summaries({"job_id": "j", "_cto_result": last_cto}, {})  # type: ignore[typeddict-item]
    assert said in state["logs"][-1].detail
