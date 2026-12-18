"""A company with no measured finance figure gets no health score and no reassuring sentence.

`finance.critical_anomalies` is projected as 0 whenever no anomaly was found, which is also what a company with no
figures looks like; that alone used to make 100/100 "stable trajectory".
"""
from __future__ import annotations

from app.services.semantic.brief import build_from_snapshot, compute_health_score
from app.services.semantic.types import CompanySemanticSnapshot, DecisionBrief, MetricPoint, Period


def _snap(metrics, locale="tr-TR") -> CompanySemanticSnapshot:
    return CompanySemanticSnapshot(org_id="o", period=Period(key="2026-12"), currency="TRY", locale=locale, metrics=metrics)


ONLY_ZERO_ANOMALIES = [MetricPoint("finance.critical_anomalies", 0, "count", confidence=1.0)]


def test_zero_anomalies_alone_gives_no_score():
    assert compute_health_score(_snap(ONLY_ZERO_ANOMALIES))[0] is None
    assert compute_health_score(_snap([]))[0] is None


def test_the_headline_is_not_reassuring_and_names_no_score():
    for locale in ("tr-TR", "en-US"):
        brief = build_from_snapshot(_snap(ONLY_ZERO_ANOMALIES, locale))
        assert brief.health_score is None
        for word in ("istikrarlı", "stable", "/100"):
            assert word not in brief.headline
    assert "puan verilmiyor" in build_from_snapshot(_snap([])).headline


def test_other_domains_without_finance_still_give_no_score():
    metrics = [*ONLY_ZERO_ANOMALIES, MetricPoint("growth.overall_roas", 3.0, "ratio", confidence=0.9)]
    assert compute_health_score(_snap(metrics))[0] is None


def test_a_measured_runway_or_margin_still_gives_a_score():
    assert compute_health_score(_snap([MetricPoint("finance.runway_months", 14.0, "months", confidence=0.95)]))[0] is not None
    assert compute_health_score(_snap([MetricPoint("finance.net_margin", 0.2, "ratio", confidence=0.95)]))[0] is not None


def test_a_stored_brief_without_a_score_comes_back_without_one():
    brief = build_from_snapshot(_snap([]))
    again = DecisionBrief.from_dict(brief.to_dict())
    assert again.health_score is None
    assert DecisionBrief.from_dict({**brief.to_dict(), "health_score": 62}).health_score == 62
