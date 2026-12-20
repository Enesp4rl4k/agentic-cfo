"""A PDF's text keeps no columns: which direction a line's one amount has, is not in the text.

An empty Borç or Alacak cell leaves no trace once a PDF is read as text, so the one amount left on a line says nothing about
the column it stood in. A bank parser that prints Borç/Alacak declares it (`debit_credit_layout`); an accounting parser's
line reader used to book every such line as an expense, without asking, at 95 % confidence. For a PDF the accounting parsers
count as that layout too: only a running balance that verifies the directions lets the rows book, otherwise the file waits
for one question (`direction.settle_rows`, reason `convention_unverified`).
"""
from __future__ import annotations

from app.parsers.base import BankParser


def yon_belirsiz_mi(parser_cls: type[BankParser], file_type: str) -> bool:
    if getattr(parser_cls, "debit_credit_layout", False):
        return True
    return file_type == "pdf" and parser_cls.__module__.startswith("app.parsers.accounting.")
