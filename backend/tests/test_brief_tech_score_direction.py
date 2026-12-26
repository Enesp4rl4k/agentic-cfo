"""The CTO score counts problems (0 healthy, 10 worst): a bad one must not lift the company's score."""
from __future__ import annotations

from app.services.semantic.brief import compute_health_score
from app.services.semantic.types import CompanySemanticSnapshot, MetricPoint, Period


def _score(tech: float) -> int:
    points = [
        MetricPoint("finance.runway_months", 9.0, "months", confidence=0.95),
        MetricPoint("tech.health_score", tech, "score", confidence=0.95, scale="risk_0_10"),
    ]
    snapshot = CompanySemanticSnapshot(
        org_id="o", period=Period(key="2026-03"), currency="TRY", locale="tr-TR", metrics=points)
    score, _ = compute_health_score(snapshot)
    assert score is not None
    return score


def test_a_worse_technology_score_lowers_the_company_score():
    assert _score(9.0) < _score(5.0) < _score(1.0)


def test_the_ends_of_the_scale():
    """9 months of 18 is half of the runway's share; the technology share is all or nothing at the ends."""
    assert _score(10.0) < 50 < _score(0.0)
