"""A statement written as plain text lines: date, description, one amount, the running balance.

    Tarih Açıklama Borç Alacak Bakiye
    02.12.2026  P4-2  4.004,00    92.092,00

No bank name is needed and none is claimed: the columns are what the file is recognised by. The text of a plain-text
PDF does not say which of Borç / Alacak an amount stood under, so the row's direction is left EMPTY (never defaulted):
the running balance chain reads it (`app.parsers.direction`), and without a chain the rows wait for a person.
A line with an amount and no balance, under a header that has a balance column, may be a balance alone: it is marked
uncertain and held.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import ClassVar

from app.core.turkish import fold
from app.parsers.base import BankParser, ParsedStatement, ParsedTransaction
from app.parsers.direction import signed_money

_AMT = r"-?\d{1,3}(?:\.\d{3})*,\d{2}-?"
_ROW = re.compile(
    rf"^[ \t]*(\d{{1,2}}[./-]\d{{1,2}}[./-]\d{{4}})[ \t]+(.+?)[ \t]+({_AMT})(?:[ \t]*(?:TL|TRY|₺))?"
    rf"(?:[ \t]+({_AMT})(?:[ \t]*(?:TL|TRY|₺))?)?[ \t]*$",
    re.MULTILINE,
)


def _header(text: str) -> str | None:
    """The column header line (spaces between the words, no delimiter), or None."""
    for line in text.splitlines():
        words = fold(line)
        if (len(line) <= 120 and not any(d in line for d in (";", "\t", ","))
                and "tarih" in words and "bakiye" in words and any(w in words for w in ("borc", "alacak", "tutar"))):
            return words
    return None


class GenelEkstreParser(BankParser):
    bank_id = "genel_ekstre"
    bank_display_name = "Genel ekstre"
    _MARKERS: ClassVar[list[str]] = []

    @classmethod
    def can_parse(cls, text: str) -> bool:
        return _header(text) is not None and _ROW.search(text) is not None

    def parse(self, text: str, file_path: str = "") -> ParsedStatement:
        statement = ParsedStatement(
            bank_name=self.bank_display_name, account_number=None, statement_period_start=None, statement_period_end=None,
        )
        has_balance = "bakiye" in (_header(text) or "")
        for m in _ROW.finditer(text):
            when = self.parse_turkish_date(m.group(1))
            balance = m.group(4)
            statement.transactions.append(ParsedTransaction(
                date=when or datetime.now(UTC),
                description=m.group(2).strip(),
                amount_cents=self.parse_turkish_amount(m.group(3)) or 0,
                tx_type="",           # the text does not say which column: the balance chain reads it
                balance_cents=signed_money(balance) if balance else None,
                raw_row=m.group(0).strip(),
                date_estimated=when is None,
                amount_uncertain=has_balance and balance is None,
            ))
        if statement.transactions:
            days = [t.date for t in statement.transactions]
            statement.statement_period_start, statement.statement_period_end = min(days), max(days)
        else:
            statement.parse_warnings.append("Ekstreden işlem çıkarılamadı.")
        return statement
