"""One reader for the CTO score (`services/tech_risk`), and it reads only a score whose source says its scale.

GitHub activity wrote its own 0-100, higher = better, into the field of the CTO's 0-10, higher = worse: a healthy
repository lowered the company's score.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.ceo.synthesis_agent import _condense_tech_summary
from app.agents.orchestration.auto_chain import _cto_has_low_velocity
from app.api.ceo import _compute_overall_health
from app.services.agent_negotiation import CTONegotiationResponder
from app.services.connectors.github_activity import overlay_from_github_data
from app.services.negotiation.consensus_engine import _extract_claims
from app.services.semantic.brief import compute_health_score
from app.services.semantic.projectors import project_from_cto
from app.services.semantic.types import CompanySemanticSnapshot, MetricPoint, Period

RUNWAY = MetricPoint("finance.runway_months", 9.0, "months", confidence=0.95)


def cto(score: float) -> dict[str, Any]:
    return {"cto_summary": {"overall_health_score": score, "score_scale": "risk_0_10"}}


def github(commits: int = 45) -> dict[str, Any]:
    return overlay_from_github_data(SimpleNamespace(commits=[{}] * commits, pull_requests=[], open_issues=0, owner="o", repo="r"))


# What the store holds from before: no word on the source. 85 is a GitHub score, 8 could be either.
UNKNOWN = [pytest.param({"cto_summary": {"overall_health_score": s, "velocity_trend": "up"}}, id=str(s)) for s in (85, 8, 1)]


def brief(last_cto: dict[str, Any] | None) -> int:
    points = [RUNWAY, *(MetricPoint.from_dict(p.to_dict()) for p in project_from_cto(last_cto))]   # stored and read back
    snapshot = CompanySemanticSnapshot(org_id="o", period=Period(key="2026-03"), currency="TRY", locale="tr-TR", metrics=points)
    score, _ = compute_health_score(snapshot)
    assert score is not None
    return score


def ceo(last_cto: dict[str, Any]) -> float | None:
    return _compute_overall_health({"tech_summary": _condense_tech_summary(last_cto)})


def asks_chro(last_cto: dict[str, Any]) -> bool:
    return _cto_has_low_velocity(SimpleNamespace(last_cto_result=last_cto))


def budget_risk(last_cto: dict[str, Any]) -> str | None:
    data = {"monthly_tech_budget_try": 100_000, "infra_waste_pct": 0.2, **last_cto["cto_summary"]}
    out: str | None = CTONegotiationResponder().build_budget_cut_response(data)["tech_health_risk"]
    return out


def claims(last_cto: dict[str, Any]) -> dict[str, Any]:
    return _extract_claims("tech_risk", SimpleNamespace(last_cto_result=last_cto, last_risk_result=None))


def test_a_healthy_repository_does_not_lower_the_company_score() -> None:
    assert github()["github_activity"]["activity_score"] == 85
    assert brief(github()) == brief(None) == 50


def test_low_and_high_technology_risk_part_in_the_right_direction() -> None:
    assert brief(cto(1.0)) > brief(None) > brief(cto(9.0))
    assert (ceo(cto(1.0)), ceo(cto(9.0))) == (90.0, 10.0)
    assert (asks_chro(cto(1.0)), asks_chro(cto(9.0))) == (False, True)
    assert (budget_risk(cto(1.0)), budget_risk(cto(9.0))) == ("low", "high")
    assert (claims(cto(1.0))["cto"].label, claims(cto(9.0))["cto"].label) == ("iyi", "kritik")


@pytest.mark.parametrize("stored", [*UNKNOWN, pytest.param(github(), id="github")])
def test_a_score_of_unknown_source_enters_nothing(stored: dict[str, Any]) -> None:
    assert brief(stored) == brief(None)
    assert ceo(stored) is None
    assert asks_chro(stored) is False
    assert budget_risk(stored) is None
    assert claims(stored) == {}


def test_a_stored_cto_analysis_from_before_the_label_is_still_read() -> None:
    """Only the CTO pipeline writes `component_scores` into this summary: the source is known."""
    old = {"cto_summary": {"overall_health_score": 9.0, "component_scores": {"tech_debt": 9.0}}}
    assert ceo(old) == 10.0 and claims(old)["cto"].value == pytest.approx(0.9) and brief(old) < brief(None)


async def test_a_github_sync_keeps_the_cto_score(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import company_context, scheduled_sync
    from app.services.connectors import github_activity
    from app.services.semantic import rebuild

    async def run(before: dict[str, Any]) -> dict[str, Any]:
        ctx = company_context.CompanyContext(org_id="o")
        ctx.last_cto_result = before

        async def load(*_: Any) -> Any:
            return ctx

        async def nothing(*_: Any, **__: Any) -> None:
            return None

        async def pull(*_: Any) -> dict[str, Any]:
            return github()

        monkeypatch.setattr(company_context, "get_company_context", load)
        monkeypatch.setattr(company_context, "save_company_context", nothing)
        monkeypatch.setattr(rebuild, "rebuild_semantic_snapshot", nothing)
        monkeypatch.setattr(github_activity, "pull_github_cto_overlay", pull)
        schedule = SimpleNamespace(source_config={}, org_id="o", schedule_id="s", source_type="github_activity")
        service = object.__new__(next(c for c in vars(scheduled_sync).values() if hasattr(c, "_run_github_overlay")))
        result = await service._run_github_overlay(schedule, None, 0)
        assert result.status == scheduled_sync.SyncStatus.SUCCESS
        stored: dict[str, Any] = ctx.last_cto_result
        return stored

    assert claims(await run(cto(9.0)))["cto"].label == "kritik"
    after = await run({"cto_summary": {"overall_health_score": 85, "velocity_trend": "flat"}})
    assert after["cto_summary"] == {"velocity_trend": "up"}     # the old GitHub number is not carried on as a CTO score
