"""The role results' figures under the names the roles write them, for every screen and prompt that states them.

The unified report, the chat prompt, the semantic layer and the benchmark each used names of their own
(`blended_cac_cents`, `cohort`, `breach_rate`, `overall_hr_score`, `overall_risk_score`), which no role writes: the
reader saw "—" or a zero. One reader per role here. None means nobody measured it; a figure a role fills with 0 when it
had nothing to divide (no conversion, no resolved ticket, no salary) is None too. Money is kuruş (`*_cents`).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.financial import format_currency_try
from app.services.hr_health import hr_health

NO_DATA = "Veri yok"


def _section(result: dict[str, Any] | None, key: str) -> dict[str, Any]:
    value = (result or {}).get(key)
    return value if isinstance(value, dict) else {}


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _positive(value: Any) -> float | None:
    """A figure whose 0 is the role's word for "could not compute"."""
    n = _num(value)
    return n if n is not None and n > 0 else None


@dataclass(frozen=True)
class MarketingFigures:
    cac_cents: float | None
    roas: float | None
    spend_cents: float | None
    ltv_cac: float | None
    retention_30d: float | None


def marketing_figures(cmo: dict[str, Any] | None) -> MarketingFigures:
    campaigns, cohorts = _section(cmo, "campaigns"), _section(cmo, "cohorts")
    spend = _positive(campaigns.get("total_spend_cents"))
    return MarketingFigures(
        cac_cents=_positive(campaigns.get("overall_cac_cents")),
        # Without spend there is no return to state; with it, 0 is a measured return.
        roas=_num(campaigns.get("overall_roas")) if spend or _positive(campaigns.get("overall_roas")) else None,
        spend_cents=spend,
        ltv_cac=_positive(cohorts.get("ltv_cac_ratio")),
        retention_30d=_positive(cohorts.get("avg_retention_30d")),
    )


def sla_breach_rate(coo: dict[str, Any] | None) -> float | None:
    """Share of the tickets with a known resolution time that breached. The role writes 0.0 when it had none of those."""
    sla = _section(coo, "sla")
    if "sla_compliance" in sla:
        kept = _num(sla["sla_compliance"])
        return None if kept is None else round(1 - kept, 4)
    return _num(sla.get("sla_breach_rate")) if _positive(sla.get("total_tickets")) else None   # stored before the key


ASSUMED_REPLACEMENT_COST_TRY = 75_000  # per departure; nobody measured it
REPLACEMENT_COST_NOTE = f"tahmini — varsayım: kişi başı {format_currency_try(ASSUMED_REPLACEMENT_COST_TRY * 100)}"


@dataclass(frozen=True)
class PeopleFigures:
    health_score: float | None          # 0-10, 10 is healthy; None too when the record may hold a risk
    headcount: float | None
    departures: float | None            # people on the departures list, whatever period it covers
    replacement_cost_cents: float | None  # the role's estimate: a fixed amount per departure
    avg_salary_cents: float | None
    below_market: float | None          # share of the employees with a market salary to compare


def people_figures(chro: dict[str, Any] | None) -> PeopleFigures:
    headcount, attrition = _section(chro, "headcount"), _section(chro, "attrition")
    comp = _section(chro, "compensation")
    salary = _positive(headcount.get("avg_salary"))
    total, employees = _positive(comp.get("total_annual_salary")), _positive(comp.get("total_employees"))
    if salary is None and total and employees:
        salary = total / employees
    compared, below = _positive(comp.get("market_compared_count")), _num(comp.get("below_market_count"))
    return PeopleFigures(
        health_score=hr_health(chro),
        headcount=_positive(headcount.get("total_headcount")),
        departures=_num(attrition.get("total_departures")),
        replacement_cost_cents=_num(attrition.get("estimated_replacement_cost")),
        avg_salary_cents=salary,
        below_market=below / compared if compared and below is not None else None,
    )


def risk_score(risk: dict[str, Any] | None) -> float | None:
    """0-10, higher is worse; None when no register, loss or indicator was measured."""
    return _num(_section(risk, "risk_summary").get("enterprise_risk_score"))


def risk_level(risk: dict[str, Any] | None) -> str | None:
    summary = _section(risk, "risk_summary")
    if summary.get("risk_posture") in (None, "no_data"):
        return None
    return str(summary.get("risk_posture_tr") or summary["risk_posture"])
