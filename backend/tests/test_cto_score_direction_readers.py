"""The CTO score counts problems (0 healthiest, 10 worst): every reader of it keeps that direction."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.connectors.github_activity import overlay_from_github_data
from app.services.negotiation.consensus_engine import AgentClaim, ConsensusEngine, _extract_claims
from app.services.temporal_intelligence import TemporalIntelligenceEngine


def _ctx(score: float | None, tech_risk: float | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        last_cto_result={"cto_summary": {"overall_health_score": score}},
        last_risk_result={"risk_summary": {"tech_risk_score": tech_risk}},
    )


def _claim(score: float) -> AgentClaim:
    return _extract_claims("tech_risk", _ctx(score))["cto"]


@pytest.mark.parametrize(("score", "value", "label"), [
    (0.0, 0.0, "iyi"), (2.0, 0.2, "iyi"), (5.0, 0.5, "orta"), (9.0, 0.9, "kritik"), (10.0, 1.0, "kritik"),
])
def test_consensus_a_high_cto_score_is_a_high_risk(score: float, value: float, label: str) -> None:
    claim = _claim(score)
    assert (claim.value, claim.label) == (pytest.approx(value), label)


async def test_consensus_two_agents_that_agree_are_not_in_conflict() -> None:
    result = await ConsensusEngine().run_consensus("o", "tech_risk", ctx=_ctx(9.0, tech_risk=9.0))
    assert result.conflicts == [] and result.agreement_score == 1.0


def test_consensus_no_score_no_claim() -> None:
    assert _extract_claims("tech_risk", _ctx(None)) == {}


def test_consensus_the_github_activity_score_is_not_read_on_the_cto_scale() -> None:
    """GitHub activity is stored in the same field as 0-100, higher = better: a busy repository is not "kritik"."""
    data = SimpleNamespace(commits=[{}] * 45, pull_requests=[], open_issues=0, owner="o", repo="r")
    ctx = SimpleNamespace(last_cto_result=overlay_from_github_data(data), last_risk_result=None)
    assert ctx.last_cto_result["cto_summary"]["overall_health_score"] == 85
    assert _extract_claims("tech_risk", ctx) == {}


def test_temporal_a_rising_cto_score_is_not_an_improvement() -> None:
    config = TemporalIntelligenceEngine()._get_metric_config("cto")
    assert config["overall_health_score"] is False
