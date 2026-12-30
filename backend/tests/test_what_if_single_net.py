"""A what-if answer holds ONE net effect, no invented optimistic/pessimistic figure, and a real monthly average.

Every expected amount is worked out by hand in the comment beside it.
"""
from __future__ import annotations

from typing import Any

import pytest

from app.services.counterfactual_engine import (
    TOTAL_OPEX,
    CounterfactualEngine,
    CounterfactualInputsMissing,
    compute_presets,
)
from app.services.decision_packet import build_preset_options
from app.services.multidomain_counterfactual import MultidomainCounterfactual


def series(months: int, start: int = 1) -> list[dict[str, Any]]:
    return [{"month": f"{2025 + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}", "in": 1, "out": 1, "net": 0}
            for m in range(start, start + months)]


def pnl(**change: Any) -> dict[str, Any]:
    """Kuruş: revenue 3.000.000 TL, rent 300.000 TL, salary 600.000 TL for the whole period."""
    return {"currency": "TRY", "revenue": 300_000_000, "total_opex": 90_000_000,
            "opex": {"rent": 30_000_000, "salary": 60_000_000}, **change}


def base_of(result: dict[str, Any]) -> dict[str, Any]:
    (base,) = [s for s in result["scenarios"] if s["name"] == "baz"]
    return base


def money_in(scenario: dict[str, Any]) -> list[Any]:
    return [e["financial_impact_try"] for e in scenario["domain_effects"] if e["financial_impact_try"] is not None]


# ── 1. one net effect ───────────────────────────────────────────────────────────────────────────────────────────

def test_marketing_card_and_summary_say_the_same_net():
    # 100.000 × 12 = 1.200.000 spent, × 3 = 3.600.000 revenue, net 2.400.000 (the card used to say 6.000.000).
    out = MultidomainCounterfactual().analyze_marketing_investment(100_000, expected_roas=3).to_dict()
    base = base_of(out)
    assert base["net_financial_impact_try"] == 2_400_000
    assert money_in(base) == [2_400_000]
    assert "₺2.400.000,00" in out["executive_summary"] and "₺2.400.000,00" in base["recommendation"]


def test_technology_revenue_is_counted_once():
    # 3.000.000 over 3 months = 1.000.000 a month; × 10 % × 12 = 1.200.000; cost 500.000 + 20.000 × 12 = 740.000.
    engine = MultidomainCounterfactual(pnl=pnl(), cashflow={"monthly_series": series(3)})
    out = engine.analyze_tech_investment(500_000, velocity_gain_pct=0.1, monthly_ops_increase_try=20_000).to_dict()
    base = base_of(out)
    assert base["net_financial_impact_try"] == 460_000
    assert money_in(base) == [460_000]
    assert "₺460.000,00" in out["executive_summary"]


@pytest.mark.parametrize(("delta", "net"), [
    # cost 2 × 50.000 × 1,225 × 12 = 1.470.000; revenue 1.000.000 × 10 % × 2 people × 10/12 × 12 = 2.000.000
    (2, 530_000),
    (-2, -530_000),
])
def test_headcount_net_is_the_finance_line_only(delta, net):
    engine = MultidomainCounterfactual(pnl=pnl(), cashflow={"monthly_series": series(3)},
                                       chro_data={"total_headcount": 20, "avg_monthly_salary_try": 50_000})
    out = engine.analyze_headcount_change(delta=delta).to_dict()
    base = base_of(out)
    assert base["net_financial_impact_try"] == net
    assert money_in(base) == [net]
    assert "varsayım" in out["executive_summary"]     # the revenue effect of a person is not company data


def test_the_horizon_is_named_not_called_a_year():
    out = MultidomainCounterfactual().analyze_marketing_investment(100_000, 3, horizon_months=6).to_dict()
    assert base_of(out)["net_financial_impact_try"] == 1_200_000
    assert "6 ay" in out["executive_summary"] and "yil" not in base_of(out)["recommendation"]


# ── 2. no figure from a fixed multiplier ────────────────────────────────────────────────────────────────────────

def _no_invented_side(scenarios: list[dict[str, Any]], amount: str) -> None:
    sides = [s for s in scenarios if s["name"] != "baz"]
    assert len(sides) == 2 and len(scenarios) == 3
    for s in sides:
        assert s[amount] is None and "varsayım" in s["not_computed_reason"]


def test_the_sides_are_null_with_a_reason_in_every_what_if():
    multi = MultidomainCounterfactual(pnl=pnl(), cashflow={"monthly_series": series(12)},
                                      chro_data={"total_headcount": 20, "avg_monthly_salary_try": 50_000})
    for result in (multi.analyze_headcount_change(2), multi.analyze_marketing_investment(100_000, 0.5),
                   multi.analyze_tech_investment(500_000, 0.1)):
        out = result.to_dict()
        _no_invented_side(out["scenarios"], "net_financial_impact_try")
        assert all(s["domain_effects"] == [] and s["multiplier"] is None and s["overall_score"] is None
                   for s in out["scenarios"] if s["name"] != "baz")
    single = CounterfactualEngine(pnl(), {"net_change": 0, "monthly_series": series(12)}, {})
    for res in (single.simulate_headcount_change(2, 50_000, 0.1), single.simulate_cost_reduction("rent", 0.2),
                single.simulate_price_increase(0.1, 0.05)):
        _no_invented_side(res.to_dict()["scenarios"], "net_impact_try")


# ── 5. the period total is divided by the months it covers ──────────────────────────────────────────────────────

@pytest.mark.parametrize(("months", "net_kurus"), [
    # rent 300.000 over N months, 20 % cut, 12 months ahead: 300.000 / N × 0,2 × 12
    (3, 24_000_000), (6, 12_000_000), (12, 6_000_000), (18, 4_000_000),
])
def test_cost_cut_uses_the_real_month_count(months, net_kurus):
    engine = CounterfactualEngine(pnl(), {"monthly_series": series(months)}, {})
    out = engine.simulate_cost_reduction("rent", 0.20).to_dict()
    assert out["base_net_impact"] == net_kurus
    assert any(f"{months} ay" in a for a in out["assumptions"])


def test_price_increase_and_monthly_baselines_use_the_real_month_count():
    engine = CounterfactualEngine(pnl(), {"net_change": 30_000_000, "monthly_series": series(3)}, {})
    assert (engine.monthly_revenue, engine.monthly_opex, engine.monthly_net_cash) == (1_000_000, 300_000, 100_000)
    # 1.000.000 × (1,10 × 0,95 − 1) × 12 = 540.000
    assert engine.simulate_price_increase(0.10, 0.05).to_dict()["base_net_impact"] == 54_000_000
    assert MultidomainCounterfactual(pnl=pnl(), cashflow={"monthly_series": series(3)}).monthly_revenue == 1_000_000


def test_without_a_month_count_the_monthly_figure_is_missing():
    for flow in ({}, {"monthly_series": []}, {"monthly_series": [{"month": "?"}]}):
        with pytest.raises(CounterfactualInputsMissing) as err:
            CounterfactualEngine(pnl(), flow, {}).simulate_cost_reduction("rent", 0.2)
        assert "kaç ay" in str(err.value)
        with pytest.raises(CounterfactualInputsMissing):
            CounterfactualEngine(pnl(), flow, {}).simulate_price_increase(0.1, 0.0)
        with pytest.raises(CounterfactualInputsMissing):
            MultidomainCounterfactual(pnl=pnl(), cashflow=flow).analyze_tech_investment(1, 0.1)
        assert compute_presets(pnl(), flow, {})[1].result is None


def test_income_outside_the_months_of_the_cash_series_is_not_divided_by_them():
    """Invoices of six months over a cash series of three: neither count is right, so none is used."""
    wide = pnl(period_start="2025-01-02", period_end="2025-06-30")
    with pytest.raises(CounterfactualInputsMissing) as err:
        CounterfactualEngine(wide, {"monthly_series": series(3)}, {}).simulate_cost_reduction("rent", 0.2)
    assert "2025-06" in str(err.value)
    inside = pnl(period_start="2025-01-02", period_end="2025-03-30")
    assert CounterfactualEngine(inside, {"monthly_series": series(3)}, {}).simulate_cost_reduction("rent", 0.2)


def test_total_expense_is_read_from_the_lines_when_the_report_has_no_total():
    """The stored report carries the lines but no `total_opex`."""
    stored = pnl()
    del stored["total_opex"]
    engine = CounterfactualEngine(stored, {"net_change": 0, "monthly_series": series(3)}, {})
    assert engine.monthly_opex == 300_000
    # (300.000 + 600.000) / 3 × 0,2 × 12 = 720.000
    assert engine.simulate_cost_reduction(TOTAL_OPEX, 0.2).to_dict()["base_net_impact"] == 72_000_000
    unknown = pnl(opex={"rent": 1, "salary": None})
    del unknown["total_opex"]
    with pytest.raises(CounterfactualInputsMissing):
        CounterfactualEngine(unknown, {"monthly_series": series(3)}, {}).simulate_cost_reduction(TOTAL_OPEX, 0.2)


def test_a_company_in_another_currency_gets_no_lira_figure():
    euro = pnl(currency="EUR")
    flow = {"net_change": 0, "monthly_series": series(12)}
    for run in (lambda: CounterfactualEngine(euro, flow, {}).simulate_cost_reduction("rent", 0.2),
                lambda: MultidomainCounterfactual(pnl=euro, cashflow=flow).analyze_tech_investment(1, 0.1)):
        with pytest.raises(CounterfactualInputsMissing) as err:
            run()
        assert "EUR" in str(err.value)


# ── the decision packet ─────────────────────────────────────────────────────────────────────────────────────────

def test_eighteen_months_of_records_give_a_yearly_effect_not_eighteen_twelfths():
    # Biggest line: salary 600.000 / 18 × 0,2 × 12 = 80.000
    cut = build_preset_options(pnl(), {"net_change": 1, "monthly_series": series(18)}, {})[2]
    assert cut["available"] is True and cut["base_net_impact"] == 8_000_000


@pytest.mark.parametrize(("months", "year", "period"), [(3, None, 300_000_000), (12, 300_000_000, None),
                                                        (18, None, 300_000_000)])
async def test_only_twelve_months_are_called_twelve_months(months, year, period):
    from types import SimpleNamespace

    from app.services.decision_packet import build_situation

    class _Db:
        async def execute(self, *_: Any) -> Any:
            return SimpleNamespace(scalar_one=lambda: 0)

    job: Any = SimpleNamespace(id="j", min_confidence=None)
    flow = {"net_change": 5, "monthly_series": series(months)}
    db: Any = _Db()
    sit = await build_situation(db, job, pnl(), flow, {})
    assert (sit["revenue_12m"], sit["revenue_period"]) == (year, period)
    assert sit["net_change_12m"] == (5 if months == 12 else None)
