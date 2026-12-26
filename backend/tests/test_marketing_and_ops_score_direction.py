"""The marketing and operations scores count problems (0 best, 10 worst): their readers keep that direction."""
from __future__ import annotations

from typing import Any

import pytest

from app.agents.cmo.orchestrator import node_cmo_summary
from app.agents.orchestration.cross_domain_hub import CrossDomainHub
from app.services.chat_role_lines import cmo_lines, coo_lines


@pytest.fixture
def prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    async def fake(**kwargs: Any) -> str:
        seen.append(kwargs["prompt"])
        return "özet"

    monkeypatch.setattr("app.platform.model_gateway.complete_text", fake)
    return seen


async def _marketing_score(roas: float, conversion: float, ltv_cac: float, churn: float) -> float:
    out = await node_cmo_summary({  # type: ignore[typeddict-item]
        "logs": [], "campaigns": {"overall_roas": roas}, "funnel": {"overall_conversion_rate": conversion},
        "cohorts": {"ltv_cac_ratio": ltv_cac, "churn_rate": churn},
    }, {})
    return out["cmo_summary"]["overall_marketing_score"]


async def test_the_marketing_pipeline_scores_the_worse_company_higher(prompts):
    assert await _marketing_score(5.0, 0.10, 4.0, 0.0) == 0.0
    assert await _marketing_score(0.3, 0.005, 0.5, 0.2) > 8


async def test_the_marketing_narrative_prompt_states_the_direction(prompts):
    await _marketing_score(0.3, 0.005, 0.5, 0.2)
    assert "Skoru (0 iyi, 10 kötü): " in prompts[0]


def _component(domain: str, summary: str, key: str, score: float | None) -> float | None:
    comps = CrossDomainHub(domain_results={domain: {summary: {key: score}}}).run().health_components
    return comps[0]["skor"] if comps else None


@pytest.mark.parametrize(("domain", "summary", "key"), [
    ("cmo", "cmo_summary", "overall_marketing_score"), ("coo", "coo_summary", "overall_ops_score"),
])
def test_a_score_that_counts_problems_lowers_the_company_health(domain, summary, key):
    assert _component(domain, summary, key, 0.0) == 100.0
    assert _component(domain, summary, key, 9.0) == 10.0
    assert _component(domain, summary, key, None) is None


def test_the_people_score_is_already_a_health_score():
    summary = {"chro_health_score": 9.0, "score_scale": "health_0_10"}
    [part] = CrossDomainHub(domain_results={"chro": {"chro_summary": summary}}).run().health_components
    assert part["skor"] == 90.0


def test_the_chat_prompt_states_the_direction():
    assert "Pazarlama Skoru (0 iyi, 10 kötü): 8.0/10" in cmo_lines({"cmo_summary": {"overall_marketing_score": 8.0}})
    assert "Operasyon Skoru (0 iyi, 10 kötü): 8.0/10" in coo_lines({"coo_summary": {"overall_ops_score": 8.0}})
