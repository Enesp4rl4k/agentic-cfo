"""The SWOT reads the technology score through its one reader: a score of unknown scale makes no claim.

An earlier GitHub sync wrote its activity score (0-100, higher = better) into the CTO's field; the SWOT said "80/10".
"""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.ceo.swot_agent import _extract_swot, assessed_domains, run_swot_from_context
from app.agents.ceo.synthesis_agent import _condense_tech_summary


def _texts(tech: dict[str, Any], hr: dict[str, Any] | None = None) -> str:
    swot = _extract_swot({}, tech, None, hr, None, None, None)
    return " | ".join(i["text"] for items in swot.values() for i in items)


@pytest.mark.parametrize("score", [80, 8.0, 2.0])
def test_a_score_of_unknown_scale_makes_no_item(score):
    tech = _condense_tech_summary({"cto_summary": {"overall_health_score": score}})
    assert _texts(tech, {"annual_turnover_rate": 0.12}) == ""
    assert "cto" not in assessed_domains({}, {"overall_health_score": score}, None, None, None)


@pytest.mark.parametrize(("score", "said"), [(8.5, "Yuksek teknoloji riski: 8.5/10"), (7.0, "Yuksek teknoloji riski: 7.0/10"),
                                             (2.5, "Dusuk teknoloji riski: 2.5/10")])
@pytest.mark.parametrize("known_by", [{"score_scale": "risk_0_10"}, {"component_scores": {"infra": 1.0}}])
def test_a_score_of_the_cto_pipeline_is_judged(score, said, known_by):
    tech = _condense_tech_summary({"cto_summary": {"overall_health_score": score, **known_by}})
    assert said in _texts(tech)
    assert "cto" in assessed_domains({}, tech, None, None, None)


async def test_the_scale_sent_with_the_data_is_read():
    async def said(cto: dict[str, Any]) -> str:
        return str((await run_swot_from_context(cto_data=cto, use_llm=False))["swot_matrix"])

    assert "teknoloji riski: 9.0/10" in await said({"overall_health_score": 9.0, "score_scale": "risk_0_10"})
    assert "teknoloji riski" not in await said({"overall_health_score": 80})
