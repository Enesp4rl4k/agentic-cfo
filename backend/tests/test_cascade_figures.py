"""The cascade screen's figures: one month count, one multiplier, one unit, the company's currency, a visible label.

Each section was written red against the code before its fix (package B, 2026-12-25).
"""
from __future__ import annotations

from typing import Any

import pytest

from app.services.cascade_simulator import CascadeSimulator, TriggerType


def months(n: int) -> dict[str, Any]:
    """A stored cash series of `n` consecutive months starting in January 2025."""
    return {"monthly_series": [{"month": f"{2025 + i // 12}-{i % 12 + 1:02d}", "net": 1} for i in range(n)]}


def impact(result: Any, domain: str) -> Any:
    return next(i for i in result.domain_impacts if str(i.domain) == domain)


# ── a. a monthly figure is the period total over the months it covers ───────────────────────────────────────────

@pytest.mark.parametrize("n", [3, 18])
def test_monthly_figures_divide_by_the_recorded_months(n: int) -> None:
    sim = CascadeSimulator(pnl={"revenue": 1_800_000, "total_opex": 900_000}, cashflow=months(n))
    assert sim.monthly_revenue == pytest.approx(1_800_000 / n)
    assert sim.monthly_opex == pytest.approx(900_000 / n)


@pytest.mark.parametrize("cashflow", [
    None,
    {"net_change": 5},
    {"monthly_series": []},
])
def test_unknown_month_count_gives_no_monthly_amount_and_says_so(cashflow: dict[str, Any] | None) -> None:
    sim = CascadeSimulator(pnl={"revenue": 1_800_000, "total_opex": 900_000}, cashflow=cashflow)
    assert sim.monthly_revenue is None and sim.monthly_opex is None and sim.monthly_burn is None
    drop = sim.simulate(TriggerType.REVENUE_DROP, drop_pct=0.3)
    cfo = impact(drop, "cfo")
    assert "eksik: ay sayısı" in cfo.description
    assert not [k for k in cfo.quantified_impact if "revenue_loss" in k]
    assert drop.to_dict()["missing_inputs"] == ["ay sayısı"]
    shock = sim.simulate(TriggerType.MARKET_SHOCK, usd_try_increase_pct=30, inflation_pct=50)
    assert "eksik: ay sayısı" in impact(shock, "cfo").description
    crisis = sim.simulate(TriggerType.CASH_CRISIS, runway_months=2.0)
    assert "eksik: ay sayısı" in impact(crisis, "cfo").description


def test_income_rows_outside_the_cash_months_leave_the_count_unknown() -> None:
    """Invoices from January, cash from March on: the cash series' three months are not the revenue's."""
    pnl = {"revenue": 900_000, "period_start": "2025-01-04", "period_end": "2025-05-30"}
    cashflow = {"monthly_series": [{"month": f"2025-{m:02d}"} for m in (3, 4, 5)]}
    assert CascadeSimulator(pnl=pnl, cashflow=cashflow).monthly_revenue is None


# ── b. the scenario multiplier enters the score once ────────────────────────────────────────────────────────────

def test_the_scenario_multiplier_enters_the_score_once() -> None:
    sim = CascadeSimulator(pnl={"revenue": 1_200_000}, cashflow=months(12))
    by_name = {s.name: s for s in sim.simulate(TriggerType.REVENUE_DROP, drop_pct=0.3).scenarios}
    base = by_name["baz"].overall_risk_score
    assert base == pytest.approx(23.0)                                    # (0.30 + 0.24 + 0.15) / 3 × 100
    assert by_name["iyimser"].overall_risk_score == pytest.approx(base * 0.6, abs=0.1)
    assert by_name["kötümser"].overall_risk_score == pytest.approx(base * 1.4, abs=0.1)


# ── c. lira, percent, months and people are not added together ──────────────────────────────────────────────────

def test_no_total_is_made_of_different_units() -> None:
    sim = CascadeSimulator(pnl={"revenue": 1_200_000, "total_opex": 1_800_000}, cashflow=months(12),
                           chro_data={"total_headcount": 100, "avg_monthly_salary_try": 40_000})
    for scenario in sim.simulate(TriggerType.CASH_CRISIS, runway_months=1.0).to_dict()["scenarios"]:
        assert scenario["total_financial_impact_try"] is None
        assert "toplanmaz" in scenario["total_financial_impact_reason"]
