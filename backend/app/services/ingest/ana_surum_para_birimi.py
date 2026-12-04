"""The currency detection of the main branch, UNCHANGED: the ORACLE of the assumption guard.

Copied verbatim from `app/services/ingest/cells.py` of `origin/master` at commit 4d3f83c7 (`_PARA_BIRIMI_ALANI`, `_ALAN_DEGERLERI`,
`_ISARETLER`, `_detect_currency`; only this docstring and the name of the entry point differ). The main branch gave this function the
whole document's text (`patch["raw_text"]`) and used its first 2000 characters, for every sheet of a workbook alike.

The oracle never SETS a currency in this branch. `hold.resolve_currency` consults it only for a row that would be given the base
currency (`currency_assumed`): if the main branch would have read a DIFFERENT currency from the document's text, the row waits
(`currency_unreadable`) instead of being accepted as the assumption. A row whose currency the main branch read the same way, or did
not read at all, is not affected.
"""
from __future__ import annotations

import re

# A currency the document STATES. Symbols and codes only count as whole tokens: "ENTRY" and
# "COUNTRY" contain TRY and say nothing about lira.
_PARA_BIRIMI_ALANI = re.compile(
    r"(?:hesap\s+para\s+birimi|para\s+birimi|d[oö]viz\s+cinsi|d[oö]viz\s+kodu|currency|account\s+currency)"
    r"\s*[:=\-]?\s*([A-Za-z₺$€£]{1,12})",
    re.IGNORECASE,
)
_ALAN_DEGERLERI = {
    "TL": "TRY", "TRY": "TRY", "TRL": "TRY", "TURK LIRASI": "TRY", "TÜRK LİRASI": "TRY", "₺": "TRY",
    "USD": "USD", "$": "USD", "DOLAR": "USD", "EUR": "EUR", "EURO": "EUR", "€": "EUR",
    "GBP": "GBP", "£": "GBP", "STERLIN": "GBP",
}
_ISARETLER = (
    ("TRY", re.compile(r"(?<![A-Z0-9])(?:TL|TRY)(?![A-Z0-9])|₺|T[ÜU]RK L[İI]RASI")),
    ("EUR", re.compile(r"(?<![A-Z0-9])(?:EUR|EURO)(?![A-Z0-9])|€")),
    ("GBP", re.compile(r"(?<![A-Z0-9])GBP(?![A-Z0-9])|£")),
    ("USD", re.compile(r"(?<![A-Z0-9])USD(?![A-Z0-9])|\$|(?<![A-Z0-9])DOLLAR(?![A-Z0-9])")),
)


def _detect_currency(raw_text: str) -> str | None:
    """
    The currency a document *states*, as an ISO-4217 code, or None.

    In this order: a header field naming it ("Hesap Para Birimi: USD", "Döviz Cinsi: EUR"), else the
    one currency whose symbol or code appears in the header (₺, TL, TRY, €, EUR, £, GBP, $, USD)
    as a whole token. A document that merely reads as Turkish has not said TRY, and used to be
    given it; a document that mentions two currencies (a "USD ALIŞ" line on a lira statement) has
    not said which one its amounts are in, so it states none. The caller decides what to do then
    (organisation base currency, marked as assumed, else the row waits for a person).
    """
    head = raw_text[:2000]
    if field := _PARA_BIRIMI_ALANI.search(head):
        value = field.group(1).strip().upper()
        if value in _ALAN_DEGERLERI:
            return _ALAN_DEGERLERI[value]
    upper = head.upper()
    found = {code for code, pattern in _ISARETLER if pattern.search(upper)}
    return found.pop() if len(found) == 1 else None


def ana_surum_para_birimi(raw_text: str) -> str | None:
    """What the main branch read as the document's currency (`_detect_currency(raw_text)`)."""
    return _detect_currency(raw_text)
