"""Turkish number and date text for the sentences in the package (the cells themselves carry real numbers and dates)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal


def tutar(cents: int) -> str:
    """`123456` -> `1.234,56` (Turkish grouping and decimal comma); a negative amount keeps its minus."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(int(cents)), 100)
    return f"{sign}{whole:,}".replace(",", ".") + f",{frac:02d}"


def kur_tutar(cents: int, para_birimi: str | None) -> str:
    """An amount with its own currency code after it; without a code it says so instead of assuming one."""
    return f"{tutar(cents)} {para_birimi}" if para_birimi else f"{tutar(cents)} (para birimi yok)"


def gun(value: date | datetime | str | None) -> str:
    """`2026-11-30` -> `30.11.2026`; nothing -> `bilinmiyor`."""
    if value is None or value == "":
        return "bilinmiyor"
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, str):
        value = date.fromisoformat(value[:10])
    return value.strftime("%d.%m.%Y")


def ondalik(cents: int) -> Decimal:
    """Cents as the exact decimal a cell holds."""
    return Decimal(int(cents)).scaleb(-2)


AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def ay_adi(ay: str) -> str:
    """`2026-11` -> `Kasım 2026`."""
    return f"{AYLAR[int(ay[5:7]) - 1]} {ay[:4]}"
