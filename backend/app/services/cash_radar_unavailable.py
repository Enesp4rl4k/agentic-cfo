"""The cash radar when it could not be computed: a reason in words, never a number and never an HTTP 500.

Prova 8 (finding 1b): one statement whose currency could not be read broke the whole radar response. A screen that
shows nothing at all is worse than one that says what is missing, so the radar endpoint answers this shape for ANY data
state it cannot compute: every figure is empty (not zero: `starting_cash_cents` is None, the verdict says no balance is
known), and `unavailable` says why in plain Turkish. No figure is made up.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.services.cash_radar import CashRadar

PREFIX = "hesaplanamadı"


def reason_of(exc: BaseException) -> str:
    """"hesaplanamadı: <reason>" in words a person can read; the exception itself goes to the log, not to the screen."""
    if isinstance(exc, ValidationError):
        why = "yüklenen bir dosyanın bilgisi (örneğin para birimi) okunamadığı için nakit tablosu kurulamadı"
    elif isinstance(exc, OperationalError):
        why = "veri tabanı şu an meşgul; birkaç saniye sonra yeniden deneyin"
    else:
        why = "nakit tablosu kurulurken beklenmeyen bir sorun çıktı; rakam gösterilmiyor"
    return f"{PREFIX}: {why}"


def unavailable_radar(anchor: date, reason: str) -> dict[str, Any]:
    return CashRadar(
        anchor_date=anchor.isoformat(), starting_cash_cents=None, starting_cash_as_of=None, weeks=[], shortfall=None,
        overdue_receivables=[], overdue_payables_cents=0, undated_receivables_cents=0, undated_payables_cents=0,
        beyond_horizon_cents=0, other_currency_items=0, not_included=[],
        verdict={"state": "no_balance", "as_of": None, "age_days": None, "text": reason, "upload_path": "/baglan"},
        unavailable=reason,
    ).to_dict()
