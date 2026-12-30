"""The stored report keeps the operating expense line by line and has no `total_opex`: the simulator adds the lines."""
from __future__ import annotations

from typing import Any

import pytest

from app.services.cascade_simulator import CascadeInputsMissing, CascadeSimulator, TriggerType
from tests.test_cascade_figures import impact, months

LINES = {"salary": 600_000, "rent": 200_000, "utilities": 100_000}
SHOCK = {"usd_try_increase_pct": 30, "inflation_pct": 50}


def _sim(pnl: dict[str, Any]) -> CascadeSimulator:
    return CascadeSimulator(pnl=pnl, cashflow=months(3))


def test_the_lines_are_added() -> None:
    sim = _sim({"revenue": 600_000, "opex": LINES})
    assert sim.monthly_opex == pytest.approx(300_000)
    cfo = impact(sim.simulate(TriggerType.MARKET_SHOCK, **SHOCK), "cfo")
    assert cfo.quantified_impact["monthly_opex_increase_try"] == 34_200     # 300.000 x (0,3 x 0,6 + 0,5 x 0,4) x 0,3


@pytest.mark.parametrize("opex", [None, {}, {"salary": None, "rent": None}, {"salary": 600_000, "rent": None}])
def test_no_lines_or_an_unknown_line_is_missing_not_zero(opex: dict[str, Any] | None) -> None:
    sim = _sim({"revenue": 600_000, "opex": opex})
    assert sim.monthly_opex is None and sim.monthly_burn is None
    with pytest.raises(CascadeInputsMissing) as exc:
        sim.simulate(TriggerType.MARKET_SHOCK, **SHOCK)
    assert exc.value.missing == ["aylık gider"]


def test_lines_that_are_all_zero_are_a_measured_zero() -> None:
    assert _sim({"revenue": 600_000, "opex": {"rent": 0}}).monthly_opex == 0.0


def test_the_burn_is_the_reports_own_loss_with_the_cost_of_goods_in_it() -> None:
    """900.000 of goods + 900.000 of expense against 1.500.000 of income: 100.000 a month, not zero."""
    sim = _sim({"revenue": 1_500_000, "cogs": 900_000, "opex": LINES, "net_income": -300_000})
    assert sim.monthly_burn == pytest.approx(100_000)
