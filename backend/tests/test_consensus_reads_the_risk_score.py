"""The consensus reads the risk score under the name the risk agent writes, and claims no agreement over missing data."""
from __future__ import annotations

from types import SimpleNamespace

from app.services.negotiation.consensus_engine import ConsensusEngine, _extract_claims


def _ctx(cfo: dict | None = None, risk: dict | None = None) -> SimpleNamespace:
    return SimpleNamespace(last_cfo_result=cfo, last_risk_result=risk)


RISK = {"risk_summary": {"enterprise_risk_score": 8.0}}


def test_the_risk_agents_score_is_a_claim():
    claim = _extract_claims("cash_risk", _ctx(risk=RISK))["risk"]
    assert (claim.value, claim.label, claim.evidence) == (0.8, "kritik", {"enterprise_risk_score": 8.0})


def test_an_unmeasured_risk_score_is_no_claim():
    assert _extract_claims("cash_risk", _ctx(risk={"risk_summary": {"enterprise_risk_score": None}})) == {}


async def test_too_little_data_is_not_full_agreement():
    for ctx in (_ctx(), _ctx(risk=RISK)):
        result = await ConsensusEngine().run_consensus("o", "cash_risk", ctx=ctx)
        assert result.agreement_score is None and "yeterli ajan verisi bulunamadı" in result.narrative


async def test_the_finance_and_the_risk_view_are_compared():
    from tests.test_runway_single_source import BURN, _case, _forecast

    forecast = _forecast(_case(int(14 * BURN), 3, basis="known"))
    result = await ConsensusEngine().run_consensus("o", "cash_risk", ctx=_ctx({"forecast": forecast}, RISK))
    assert len(result.conflicts) == 1 and result.agreement_score is not None and result.agreement_score < 0.5
