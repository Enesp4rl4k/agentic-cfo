"""Which lines of a sheet STATE a currency, and the assumption guard.

Only an explicit statement may SET a row's currency (`sayfalar._sayfa_para_birimi`). A HEADER line (above the table) states it when
a currency label ("Para Birimi", "Hesap Para Birimi", "Döviz Cinsi", "Currency", also "... Kodu" / "... Code", the code optionally
in parentheses) is followed directly by ONE code and the rest of that line holds no second currency code and no number; or when the
whole line is "Tüm tutarlar USD cinsindendir" / "All amounts in USD". No line below the header states anything.

ASSUMPTION GUARD (`disaridaki_anmalar`): a row with no explicit source is given the confirmed base currency (marked assumed) only if
no currency code or symbol other than that currency appears anywhere in the sheet OUTSIDE the movement rows' own cells: in a header
line, a line between the header and the movements, a dateless line between or after the movements, a second table, a column name.
Such a mention sets nothing and never overrides an explicit source; it only makes the row wait (`currency_unreadable`).
"""
from __future__ import annotations

import re
from typing import Any

_KOD = r"([A-Za-z₺$€£]{1,12})"
_KODLAR = {"TL": "TRY", "TRL": "TRY", "YTL": "TRY", "TRY": "TRY", "₺": "TRY", "USD": "USD", "$": "USD", "EUR": "EUR", "€": "EUR",
           "GBP": "GBP", "£": "GBP", "CHF": "CHF", "JPY": "JPY", "¥": "JPY", "RUB": "RUB", "CNY": "CNY", "SAR": "SAR", "AED": "AED",
           "PLN": "PLN", "RON": "RON"}
_CUMLELER = (
    re.compile(rf"\s*t[üu]m\s+tutarlar\s+{_KOD}\s+cinsindendir\.?\s*", re.IGNORECASE),
    re.compile(rf"\s*all\s+amounts\s+(?:are\s+)?in\s+{_KOD}\.?\s*", re.IGNORECASE),
)
_ETIKET = re.compile(
    r"(?:hesap\s+para\s+birimi|account\s+currency|para\s+birimi|para\s+cinsi|d[oö]viz\s+cinsi|d[oö]viz\s+kodu|d[oö]viz\s+t[üu]r[üu]|currency)"
    rf"(?:\s+(?:kodu|code))?\s*[:=\-]?\s*\(?\s*{_KOD}\s*\)?",
    re.IGNORECASE,
)
# Whole-word codes (and symbols) that mention a currency. The extra codes are matched in capitals only ("Cad." is a street).
_ANMA = re.compile(r"(?<![^\W\d_])(?:tl|try|trl|ytl|usd|eur|gbp)(?![^\W\d_])|(?<![A-Za-z])(?:CHF|JPY|RUB|CNY|SAR|AED|PLN|RON)(?![A-Za-z])|[₺$€£¥]",
                   re.IGNORECASE)
_BUYUK = {"CHF", "JPY", "RUB", "CNY", "SAR", "AED", "PLN", "RON"}


def _kod(ham: str) -> str | None:
    return _KODLAR.get(ham.strip().upper())


def baslik_beyani(satir: str) -> str | None:
    """The currency a header line STATES (strict), as an ISO code; None when it states none (a mere mention is the guard's business)."""
    for kalip in _CUMLELER:
        if (m := kalip.fullmatch(satir)) and (kod := _kod(m.group(1))):
            return kod
    for m in _ETIKET.finditer(satir):
        if kod := _kod(m.group(1)):
            kalan = f"{satir[:m.start()]} {satir[m.end():]}"
            if not re.search(r"\d", kalan) and not anmalar(kalan):
                return kod
    return None


def anmalar(metin: str) -> set[str]:
    """Every currency a text mentions (ISO codes; whole words and symbols)."""
    out = set()
    for j in _ANMA.findall(metin):
        if j.upper() in _BUYUK and j != j.upper():
            continue
        if kod := _kod(j):
            out.add(kod)
    return out


def disaridaki_anmalar(basliklar: list[str], ust_satirlar: tuple[str, ...], hareketsiz_satirlar: list[list[Any]]) -> set[str]:
    """The currencies mentioned outside the movement rows' cells: header lines, column names, every line of the table that is not a
    movement (between the header and the movements, between or after them, a second table)."""
    metinler = [*ust_satirlar, *basliklar, *(" ".join(str(c) for c in row if isinstance(c, str)) for row in hareketsiz_satirlar)]
    return {k for m in metinler for k in anmalar(m)}
