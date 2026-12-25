"""What a cloud bill says about a month, and the one assumption behind its "waste".

The bill's rows are added over every month it covers; only a total divided by those months is a monthly amount. The waste
is not measured: it is a fixed share of what test and development environments cost, so it is never shown without saying so.
"""
from __future__ import annotations

import re
from typing import Any

REDUCIBLE_SHARE = 0.6  # of a non-production service's cost
ASSUMPTION = f"tahmini, varsayım: %{REDUCIBLE_SHARE * 100:.0f}"
_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


def billed_months(rows: list[dict[str, Any]]) -> int | None:
    """How many months the bill covers; None unless every row names its month (YYYY-MM)."""
    months = {str(r.get("date") or "") for r in rows}
    return len(months) if months and all(_MONTH.fullmatch(m) for m in months) else None


def per_month(total_cents: int, months: int | None) -> int | None:
    return round(total_cents / months) if months else None


def waste_amount(infra: dict[str, Any]) -> tuple[int, str]:
    """(kuruş, what it is) — the monthly waste when the bill's months are known, else the whole bill's."""
    monthly = infra.get("waste_monthly_cents")
    if monthly is not None:
        return monthly, f"aylık, {ASSUMPTION}"
    return infra.get("waste_estimate_cents") or 0, f"fatura dönemi toplamı, {ASSUMPTION}"


def tech_waste_amount(tech: dict[str, Any]) -> tuple[int, str]:
    """`waste_amount` of the CEO layer's technology summary."""
    return waste_amount({
        "waste_monthly_cents": tech.get("infra_waste_monthly_cents"), "waste_estimate_cents": tech.get("infra_waste_cents")})
