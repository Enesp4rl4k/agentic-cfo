"""The forecast scorecard (Plan v10 O5): what the radar said four weeks ago against what the bank proved.

Grading speaks only from two things: a radar forecast that was written down at the time
(`radar_forecast_log`) and a balance a bank statement proves (`bank_accounts.proven_balances`).
Without either it names which one is missing and gives no number. Nothing is estimated here.

The day graded is the day of the latest proven balance (a person cannot be graded against a balance
the bank has not shown yet); a caller may name another day, and then the balance must be of that very day.
The gap is the proven balance minus the forecast, as a share of the proven balance. Tiers, as the
screen words them: up to 10 % high, up to 25 % moderate, above that low.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_today
from app.services.bank_accounts import proven_balances
from app.services.radar_forecast_log import forecast_for_target

HIGH_PCT = 10.0
MODERATE_PCT = 25.0


def _tier(variance_pct: float) -> str:
    size = abs(variance_pct)
    if size <= HIGH_PCT:
        return "HIGH"
    return "MODERATE" if size <= MODERATE_PCT else "LOW"


def _result(org_id: str, target: date, weeks: int, tier: str, summary: str, **figures: Any) -> dict[str, Any]:
    return {
        "org_id": org_id, "target_date": target.isoformat(), "lookback_weeks": weeks,
        "projected_end_balance_cents": None, "actual_proven_balance_cents": None,
        "actual_proven_balance_as_of": None, "variance_cents": None, "variance_pct": None,
        "accuracy_tier": tier, "summary": summary, **figures,
    }


async def radar_backtest(
    db: AsyncSession, org_id: str, *, target: date | None = None, lookback_weeks: int = 4,
) -> dict[str, Any]:
    """The scorecard of `org_id`: always an answer, with the reason when there is no number."""
    opening = (await proven_balances(db, org_id))["opening"]
    proven_day = date.fromisoformat(str(opening["date"])[:10]) if opening else None
    day = target or proven_day or business_today()
    if opening is None or proven_day is None or proven_day != day:
        return _result(
            org_id, day, lookback_weeks, "NO_ACTUAL",
            "Bu tarih için bankanın kanıtladığı bir bakiye henüz yok; karşılaştırma yapılamıyor.",
        )
    actual = int(opening["balance_cents"])
    as_of = proven_day.isoformat()
    forecast = await forecast_for_target(db, org_id, target=day, weeks=lookback_weeks)
    if forecast is None:
        return _result(
            org_id, day, lookback_weeks, "NO_FORECAST_SNAPSHOT",
            f"{lookback_weeks} hafta önce saklanmış bir radar tahmini yok; karşılaştırılacak geçmiş tahmin henüz oluşmadı.",
            actual_proven_balance_cents=actual, actual_proven_balance_as_of=as_of,
        )
    if forecast.end_balance_cents is None:
        return _result(
            org_id, day, lookback_weeks, "NO_FORECAST_SNAPSHOT",
            f"{lookback_weeks} hafta önceki radarda başlangıç bakiyesi bilinmiyordu; o gün bir bakiye tahmini "
            "yapılmadığı için karşılaştırma yok.",
            actual_proven_balance_cents=actual, actual_proven_balance_as_of=as_of,
        )
    variance = actual - forecast.end_balance_cents
    figures = {
        "projected_end_balance_cents": forecast.end_balance_cents,
        "actual_proven_balance_cents": actual, "actual_proven_balance_as_of": as_of,
        "variance_cents": variance,
    }
    if actual == 0:
        return _result(org_id, day, lookback_weeks, "ZERO_ACTUAL",
                       "Gerçekleşen bakiye sıfır; sapma yüzdesi hesaplanamaz.", **figures)
    pct = round(variance / abs(actual) * 100, 1)
    return _result(
        org_id, day, lookback_weeks, _tier(pct),
        f"{lookback_weeks} hafta önceki tahminle bankanın kanıtladığı bakiye arasındaki fark %{abs(pct):.1f}.",
        variance_pct=pct, **figures,
    )
