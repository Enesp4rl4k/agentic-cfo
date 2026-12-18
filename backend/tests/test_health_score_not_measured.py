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


def test_a_measured_runway_gives_a_score_a_margin_alone_does_not():
    assert compute_health_score(_snap([MetricPoint("finance.runway_months", 14.0, "months", confidence=0.95)]))[0] is not None
    # Changed on purpose: a margin alone used to carry a score (a one-day statement made 28/100 into 76/100 "stable"
    # while the weekly view said the runway was unknown).
    only_margin = [MetricPoint("finance.net_margin", 0.656, "ratio", confidence=0.95)]
    assert compute_health_score(_snap(only_margin))[0] is None
    brief = build_from_snapshot(_snap(only_margin))
    assert brief.health_score is None
    for word in ("istikrarlı", "/100"):
        assert word not in brief.headline
    assert "puan verilmiyor" in brief.headline


def test_a_runway_below_the_confidence_gate_is_not_measured():
    assert compute_health_score(_snap([MetricPoint("finance.runway_months", 14.0, "months", confidence=0.5)]))[0] is None


def test_a_one_day_statement_projects_no_margin_but_a_month_does():
    from app.services.semantic.projectors import project_from_cfo

    def ids(days):
        pnl = {"net_margin": 0.656, "gross_margin": 1.0, "revenue": 18000, "period_days": days}
        return {m.metric_id for m in project_from_cfo({"dashboard": {"pnl": pnl}})}

    assert "finance.net_margin" not in ids(1) and "finance.gross_margin" not in ids(1)
    assert "finance.net_margin" not in ids(None)
    assert "finance.net_margin" in ids(28)


def test_pnl_reports_the_dated_span_it_rests_on():
    from app.agents.pnl_agent import _compute_pnl

    txs = [
        {"type": "income", "amount_cents": 1000, "transaction_date": "2026-12-18", "currency": "TRY"},
        {"type": "expense", "amount_cents": 400, "category": "other_expense", "transaction_date": "2026-12-18", "currency": "TRY"},
    ]
    one = _compute_pnl(txs, "TRY")
    assert (one["period_days"], one["period_start"], one["period_end"]) == (1, "2026-12-18", "2026-12-18")
    more = _compute_pnl([*txs, {"type": "income", "amount_cents": 5, "transaction_date": "2027-01-17", "currency": "TRY"}], "TRY")
    assert more["period_days"] == 31
    assert _compute_pnl([{"type": "income", "amount_cents": 5, "currency": "TRY"}], "TRY")["period_days"] is None


def test_nothing_measured_says_so_without_a_reassurance_or_a_confidence():
    for locale in ("tr-TR", "en-US"):
        brief = build_from_snapshot(_snap(ONLY_ZERO_ANOMALIES, locale))
        assert brief.nothing_measured is True
        assert not any(w in brief.findings[0].statement for w in ("dikkat çeken bir uyarı yok", "No alerts stand out"))
        assert DecisionBrief.from_dict(brief.to_dict()).nothing_measured is True
    assert "kâr marjı ölçülemedi" in build_from_snapshot(_snap([])).findings[0].statement


def test_a_measured_period_keeps_the_no_alert_sentence():
    brief = build_from_snapshot(_snap([MetricPoint("finance.runway_months", 24.0, "months", confidence=0.95)]))
    assert brief.nothing_measured is False
    assert "dikkat çeken bir uyarı yok" in brief.findings[0].statement


def test_a_stored_brief_without_a_score_comes_back_without_one():
    brief = build_from_snapshot(_snap([]))
    again = DecisionBrief.from_dict(brief.to_dict())
    assert again.health_score is None
    assert DecisionBrief.from_dict({**brief.to_dict(), "health_score": 62}).health_score == 62


def test_a_days_revenue_alone_is_not_a_measurement_an_alert_can_rest_on():
    """Pilot: a 6-row, one-day statement gave revenue, EBITDA and cash flow, no runway, no margin: the brief said
    "no alert, confidence 90%" with a 'checked' badge. A day's takings are figures, but nothing an alert looks at."""
    one_day = [
        MetricPoint("finance.revenue", 1_800_000, "cents", confidence=0.9),
        MetricPoint("finance.ebitda", 1_180_450, "cents", confidence=0.9),
        MetricPoint("finance.operating_cashflow", 1_180_450, "cents", confidence=0.9),
        MetricPoint("finance.canonical_inflow", 1_800_000, "cents", confidence=0.95),
        MetricPoint("finance.critical_anomalies", 0, "count", confidence=1.0),
    ]
    brief = build_from_snapshot(_snap(one_day))
    assert brief.nothing_measured is True and brief.health_score is None
    assert "dikkat çeken bir uyarı yok" not in brief.findings[0].statement
    assert "ölçülemedi" in brief.headline
