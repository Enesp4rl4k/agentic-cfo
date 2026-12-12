"""Bültenin tarih ve bakiye notu metinleri (monday_briefing.py'den ayrıldı)."""

from __future__ import annotations

from datetime import date

_MONTHS_TR = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)  # fmt: skip


def tr_date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {_MONTHS_TR[d.month - 1]}"


def balance_note(as_of: str | None, age_days: int, stale: bool) -> str:
    """Where the balance comes from; a stale one says it may no longer be true."""
    if as_of is None:
        return ""
    if stale:
        return (
            f"{tr_date(as_of)} tarihli ekstreye göre, {age_days} gün önceki bakiye; "
            "güncel kasanız farklı olabilir"
        )
    return f"{tr_date(as_of)} ekstresine göre"
