"""Which lines of a sheet STATE a currency, and the assumption guard.

Only an explicit statement may SET a row's currency (`sayfalar._sayfa_para_birimi`). A HEADER line (above the table) states it when
a currency label ("Para Birimi", "Hesap Para Birimi", "Döviz Cinsi", "Currency", also "... Kodu" / "... Code", the code optionally
in parentheses) is followed directly by ONE code or name and the rest of that line holds no second currency code or name and no
number; or when the whole line is "Tüm tutarlar USD cinsindendir" / "All amounts in USD". No line below the header states anything.

ASSUMPTION GUARD (`disaridaki_anmalar`): a row with no explicit source is given the confirmed base currency (marked assumed) only if
no currency code, symbol or spelled-out name other than that currency appears anywhere in the sheet OUTSIDE the movement rows' own
cells: in a header line, a line between the header and the movements, a dateless line between or after the movements, a second table,
a column name. Such a mention sets nothing and never overrides an explicit source; it only makes the row wait (`currency_unreadable`).
A second, independent guard (the oracle, `ana_surum_para_birimi`) sits in `hold.resolve_currency`.

Names and codes are matched on Turkish-folded text (`app.core.turkish.fold`): "TÜRK LİRASI", "Türk Lirası" and "turk lirasi" are one.
"""
from __future__ import annotations

import re
from typing import Any

from app.core.turkish import fold

# Folded names and codes -> ISO code. Names spelled out ("us dollar", "euro", "avro", "sterlin", "turk lirasi") are currencies too.
_KODLAR = {"tl": "TRY", "trl": "TRY", "ytl": "TRY", "try": "TRY", "₺": "TRY", "turk lirasi": "TRY",
           "usd": "USD", "$": "USD", "dolar": "USD", "dollar": "USD", "us dollar": "USD", "us dolar": "USD", "amerikan dolari": "USD",
           "eur": "EUR", "€": "EUR", "euro": "EUR", "avro": "EUR",
           "gbp": "GBP", "£": "GBP", "sterlin": "GBP", "chf": "CHF", "jpy": "JPY", "¥": "JPY", "rub": "RUB", "cny": "CNY",
           "sar": "SAR", "aed": "AED", "pln": "PLN", "ron": "RON"}
_AD = "|".join(sorted((re.escape(k).replace(r"\ ", r"\s+") for k in _KODLAR if not k.isascii() or len(k) > 1 or k.isalpha()), key=len, reverse=True))
_TOKEN = rf"({_AD}|[a-z]{{1,12}})"
_ANMA = re.compile(rf"(?<![a-z0-9])(?:{_AD})(?![a-z0-9])|[₺$€£¥]")
_CUMLELER = (
    re.compile(rf"\s*tum\s+tutarlar\s+{_TOKEN}\s+cinsindendir\.?\s*"),
    re.compile(rf"\s*all\s+amounts\s+(?:are\s+)?in\s+{_TOKEN}\.?\s*"),
)
_ETIKET = re.compile(
    r"(?:hesap\s+para\s+birimi|account\s+currency|para\s+birimi|para\s+cinsi|doviz\s+cinsi|doviz\s+kodu|doviz\s+turu|currency)"
    rf"(?:\s+(?:kodu|code))?[\s:=\-]*(?:\([\s]*)?{_TOKEN}(?![a-z0-9])[\s]*\)?",
)


MAX_BEYAN_SATIRI = 300


def _kod(ham: str) -> str | None:
    return _KODLAR.get(re.sub(r"\s+", " ", ham.strip()))


def baslik_beyani(satir: str) -> str | None:
    """The currency a header line STATES (strict), as an ISO code; None when it states none (a mere mention is the guard's business)."""
    if len(satir) > MAX_BEYAN_SATIRI:      # a statement line is short; a long one is never read (uploaded text)
        return None
    satir = fold(satir)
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
    """Every currency a text mentions (ISO codes, symbols, spelled-out names; whole words)."""
    return {kod for j in _ANMA.findall(fold(metin)) if (kod := _kod(j))}


def disaridaki_anmalar(basliklar: list[str], ust_satirlar: tuple[str, ...], hareketsiz_satirlar: list[list[Any]]) -> set[str]:
    """The currencies mentioned outside the movement rows' cells: header lines, column names, every line of the table that is not a
    movement (between the header and the movements, between or after them, a second table)."""
    metinler = [*ust_satirlar, *basliklar, *(" ".join(str(c) for c in row if isinstance(c, str)) for row in hareketsiz_satirlar)]
    return {k for m in metinler for k in anmalar(m)}
