"""The one place a stored CFO report (lira) becomes the kuruş figures a CFO pipeline produces.

`report_agent._build_dashboard_json` divides every scalar money figure by 100, and that report is what the database and
the company context hold. The CEO layer, the counterfactual engine, the decision packet and the board-deck PDF are
written against kuruş. Series arrays (`monthly_series`, scenario `months`) are kuruş in the report already and pass
through untouched, as do ratios (margins) and month counts.

The two units have two types: `StoredCfoReport` is what was read from storage, `KurusCfo` is what a kuruş reader takes.
"""
from __future__ import annotations

from typing import Any, NewType

StoredCfoReport = NewType("StoredCfoReport", dict[str, Any])   # lira
KurusCfo = NewType("KurusCfo", dict[str, Any])                 # a CFO pipeline's own state, or a converted report

_PNL_MONEY_KEYS = ("revenue", "cogs", "gross_profit", "ebitda", "net_income", "total_opex")
_CF_MONEY_KEYS = ("operating", "investing", "financing", "net_change")


def _x100(value: Any) -> Any:
    """Lira figure → kuruş; anything that isn't a number passes through."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return round(value * 100)


def _pnl_to_kurus(pnl: dict[str, Any]) -> dict[str, Any]:
    out = dict(pnl)
    for key in _PNL_MONEY_KEYS:
        if key in out:
            out[key] = _x100(out[key])
    opex = out.get("opex")
    if isinstance(opex, dict):
        out["opex"] = {k: _x100(v) for k, v in opex.items()}
    return out


def _cashflow_to_kurus(cashflow: dict[str, Any]) -> dict[str, Any]:
    out = dict(cashflow)
    for key in _CF_MONEY_KEYS:
        if key in out:
            out[key] = _x100(out[key])
    return out


def _forecast_to_kurus(forecast: dict[str, Any]) -> dict[str, Any]:
    out = dict(forecast)
    scenarios = out.get("scenarios")
    if isinstance(scenarios, dict):
        converted: dict[str, Any] = {}
        for name, scenario in scenarios.items():
            if isinstance(scenario, dict) and "twelve_month_net" in scenario:
                scenario = {**scenario, "twelve_month_net": _x100(scenario["twelve_month_net"])}
            converted[name] = scenario
        out["scenarios"] = converted
    return out


def stored_report_to_kurus(report: StoredCfoReport) -> KurusCfo:
    """The report with `pnl`, `cashflow` and `forecast` in kuruş; every other key as it was. {} stays {}."""
    out = dict(report)
    for key, convert in (("pnl", _pnl_to_kurus), ("cashflow", _cashflow_to_kurus), ("forecast", _forecast_to_kurus)):
        if isinstance(out.get(key), dict):
            out[key] = convert(out[key])
    return KurusCfo(out)
