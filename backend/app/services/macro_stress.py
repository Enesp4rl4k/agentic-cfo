"""FX / interest / collection-delay stress test — pure, deterministic, testable.

``POST /macro/simulate`` used to compute this inline, with three honesty bugs:

- the dashboard ``pnl`` scalars are **lira period totals** (report_agent
  boundary — the same fact ``semantic.projectors`` converts), but they were read
  as monthly kuruş, so every lira output came back 100× too small and the
  "monthly" opex was the whole period's;
- with no CFO analysis it invented a company (runway 12, opex ₺100k, revenue
  ₺150k) and showed the result as if it were the user's;
- a profitable company (forecast never goes cash-negative → ``runway_months``
  is ``None``) was shown a 12-month runway.

Here the baseline comes only from the org's own CFO result
(:func:`baseline_from_cfo` returns ``None`` when there is none), money is kuruş
integers inside, and every modelling constant is surfaced in
:data:`ASSUMPTIONS` so the UI can label the output as an estimate.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.runway import NOT_BURNING, is_watch, level_for_months
from app.services.runway_display import runway_for_display

# Modelling assumptions — rule-based, not measured. Returned with every result.
FX_EXPOSURE_RATIO = 0.25       # share of opex priced in USD/EUR (cloud, licences, imports)
FX_USD_SHARE = 0.5             # split of that exposure between USD and EUR
WC_DEBT_MONTHS = 2             # working-capital debt ≈ this many months of opex
DELAY_DRAG_PER_30_DAYS = 0.10  # share of monthly revenue frozen per 30 days of delay
DELAY_DRAG_CAP = 0.30
DELAY_AMORTIZE_MONTHS = 6      # frozen revenue spread over this many months
RUNWAY_ELASTICITY = 1.5        # runway shrink per unit of burn increase / opex
RUNWAY_FLOOR = 0.20            # runway never contracts below this share

ASSUMPTIONS: dict[str, float] = {
    "fx_exposure_ratio": FX_EXPOSURE_RATIO,
    "fx_usd_share": FX_USD_SHARE,
    "working_capital_debt_months": WC_DEBT_MONTHS,
    "delay_drag_per_30_days": DELAY_DRAG_PER_30_DAYS,
    "delay_drag_cap": DELAY_DRAG_CAP,
    "delay_amortize_months": DELAY_AMORTIZE_MONTHS,
    "runway_elasticity": RUNWAY_ELASTICITY,
    "runway_floor": RUNWAY_FLOOR,
}


@dataclass(frozen=True)
class ShockInputs:
    usd_shock_pct: float
    eur_shock_pct: float
    interest_rate_delta_bp: float
    payment_delay_days: int


@dataclass(frozen=True)
class StressBaseline:
    """Monthly figures (kuruş) derived from the org's own CFO analysis."""

    monthly_opex_kurus: int
    monthly_revenue_kurus: int
    monthly_net_kurus: int
    months_observed: int
    # ``None`` = the forecast never goes cash-negative (no runway limit), or no runway is known.
    runway_months: float | None
    # What the runway rests on (`runway_display`): "known" | "assumed" | "unverified" | "unknown".
    runway_basis: str = "unknown"
    # True only when the runway block itself says the company is not burning cash (a limit that is really absent);
    # a runway that is merely unknown (no balance, no figure) is NOT "no limit".
    runway_unlimited: bool = False


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _lira_to_kurus(lira: float) -> int:
    return round(lira * 100)


def _period_opex(pnl: dict[str, Any]) -> float | None:
    """Period opex in lira: ``total_opex`` (pnl_agent shape) or the sum of the
    per-category ``opex`` the persisted dashboard carries (report_agent)."""
    total = _num(pnl.get("total_opex"))
    if total is not None:
        return total
    by_category = pnl.get("opex")
    if not isinstance(by_category, dict) or not by_category:
        return None
    parts = [_num(v) for v in by_category.values()]
    if any(p is None for p in parts):
        return None
    return sum(p for p in parts if p is not None)


def baseline_from_cfo(cfo_result: dict[str, Any] | None) -> StressBaseline | None:
    """Monthly baseline from ``last_cfo_result`` (dashboard shape, lira totals).

    Returns ``None`` — never a made-up company — when the analysis is missing,
    has no revenue/opex figures, or no monthly series to turn totals into months.
    """
    if not cfo_result:
        return None
    pnl = cfo_result.get("pnl") or {}
    cashflow = cfo_result.get("cashflow") or {}
    forecast = cfo_result.get("forecast") or {}

    revenue = _num(pnl.get("revenue"))
    opex = _period_opex(pnl)
    if revenue is None or opex is None:
        return None
    months = len(cashflow.get("monthly_series") or [])
    if months <= 0:
        return None
    net = _num(pnl.get("net_income"))
    if net is None:
        net = revenue - (_num(pnl.get("total_expenses")) or opex)

    view = runway_for_display(forecast)
    runway = view.months
    block = forecast.get("runway")
    unlimited = runway is None and isinstance(block, dict) and block.get("status") == NOT_BURNING

    return StressBaseline(
        monthly_opex_kurus=_lira_to_kurus(opex / months),
        monthly_revenue_kurus=_lira_to_kurus(revenue / months),
        monthly_net_kurus=_lira_to_kurus(net / months),
        months_observed=months,
        runway_months=runway,
        runway_basis=view.basis,
        runway_unlimited=unlimited,
    )


def _risk_level(stressed_runway: float, *, proven: bool) -> str:
    """The stressed runway's class is the service's; CRITICAL only on the authority of a proven baseline."""
    level = level_for_months(stressed_runway, proven=proven)
    if level == "critical":
        return "CRITICAL"
    if level == "warning":
        return "HIGH"
    return "MODERATE" if is_watch(stressed_runway) else "LOW"


def recommendation_codes(shock: ShockInputs) -> list[str]:
    """Mitigation codes; the UI owns the wording (tr/en)."""
    codes: list[str] = []
    if max(shock.usd_shock_pct, shock.eur_shock_pct) > 10.0:
        codes += ["fx_contracts_to_try", "fx_hedge"]
    if shock.interest_rate_delta_bp > 300.0:
        codes.append("fixed_rate_loans")
    if shock.payment_delay_days > 10:
        codes.append("early_payment_discount")
    return codes


def simulate(shock: ShockInputs, baseline: StressBaseline) -> dict[str, Any]:
    """Stressed monthly cost and runway for one shock scenario."""
    opex = baseline.monthly_opex_kurus

    # 1. FX: the exposed share of opex reprices with each currency's shock.
    blended_fx_pct = (
        shock.usd_shock_pct * FX_USD_SHARE + shock.eur_shock_pct * (1 - FX_USD_SHARE)
    )
    fx_kurus = int(opex * FX_EXPOSURE_RATIO * blended_fx_pct / 100.0)

    # 2. Interest: annual rate delta on working-capital debt, per month.
    rate_delta_pct = shock.interest_rate_delta_bp / 100.0
    interest_kurus = int(opex * WC_DEBT_MONTHS * rate_delta_pct / 100.0 / 12.0)

    # 3. Collection delay: frozen revenue, amortised.
    drag = min(DELAY_DRAG_CAP, shock.payment_delay_days / 30.0 * DELAY_DRAG_PER_30_DAYS)
    delay_kurus = int(baseline.monthly_revenue_kurus * drag / DELAY_AMORTIZE_MONTHS)

    increase = max(0, fx_kurus + interest_kurus + delay_kurus)
    net_after = baseline.monthly_net_kurus - increase

    if baseline.runway_months is None:
        # No runway limit in the forecast: say whether the shock breaks that,
        # without inventing a month count we cannot know (no cash balance).
        stressed_runway = None
        runway_delta = None
        risk_level = "CASH_NEGATIVE" if net_after < 0 else "LOW"
    else:
        ratio = increase / max(1, opex)
        factor = max(RUNWAY_FLOOR, 1.0 - ratio * RUNWAY_ELASTICITY)
        stressed_runway = round(baseline.runway_months * factor, 1)
        runway_delta = round(stressed_runway - baseline.runway_months, 1)
        risk_level = _risk_level(stressed_runway, proven=baseline.runway_basis == "known")

    return {
        "baseline_runway_months": baseline.runway_months,
        "baseline_runway_basis": baseline.runway_basis,
        # "none": the forecast never runs out of cash; "unknown": no runway could be computed (never shown as a limit).
        "runway_limit": "none" if baseline.runway_months is None and baseline.runway_unlimited else (
            "unknown" if baseline.runway_months is None else "finite"
        ),
        "stressed_runway_months": stressed_runway,
        "runway_delta_months": runway_delta,
        "monthly_cost_increase_kurus": increase,
        "monthly_cost_increase_lira": round(increase / 100.0, 2),
        "additional_fx_cost_lira": round(fx_kurus / 100.0, 2),
        "additional_interest_cost_lira": round(interest_kurus / 100.0, 2),
        "additional_delay_cost_lira": round(delay_kurus / 100.0, 2),
        "monthly_net_after_shock_lira": round(net_after / 100.0, 2),
        "months_observed": baseline.months_observed,
        "risk_level": risk_level,
        "recommendations": recommendation_codes(shock),
        "data_source": "estimated",
        "assumptions": dict(ASSUMPTIONS),
    }
