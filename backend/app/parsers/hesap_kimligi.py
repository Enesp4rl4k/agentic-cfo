"""Which account a statement is from, when its header says. Split out of `direction.py` (600-line ceiling)."""
from __future__ import annotations

import re

from app.core.turkish import fold

_IBAN = re.compile(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.IGNORECASE)
_ACCOUNT_NO = re.compile(r"hesap\s*(?:no|numaras[ıi])\s*[:\-]?\s*(\d[\d\s\-]{5,})", re.IGNORECASE)
_BANKS = ("akbank", "garanti", "is bankasi", "ziraat", "yapi kredi", "qnb", "enpara", "halkbank", "vakifbank",
          "denizbank", "teb", "ing", "kuveyt turk", "albaraka", "fibabanka", "odeabank", "sekerbank", "papara")


def iban_in(text: str) -> str:
    """The one IBAN a text names, spaces removed and upper-cased; "" when it names none or more than one."""
    found = {re.sub(r"\s", "", m).upper() for m in _IBAN.findall(text or "")}
    return next(iter(found)) if len(found) == 1 else ""


def statement_identity(text: str) -> str:
    """Which account a statement is from, when its header says: IBAN, else account number, else bank name; "" if none."""
    head = (text or "")[:4000]
    if m := _IBAN.search(head):
        return "iban:" + re.sub(r"\s", "", m.group(0)).upper()
    if m := _ACCOUNT_NO.search(head):
        return "acct:" + re.sub(r"\D", "", m.group(1))
    folded = " " + fold(head) + " "
    for bank in _BANKS:
        if f" {bank} " in folded or f" {bank}," in folded:
            return "bank:" + bank
    return ""
