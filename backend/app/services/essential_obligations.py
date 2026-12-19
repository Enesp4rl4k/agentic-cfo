"""Which of the essential obligations (rent, payroll, tax) a company has ENTERED, and which are still missing.

A single entered invoice or planned payment says nothing about the rent, the payroll or the tax: the radar may call a
route "reassuring" only when it rests on those too. Each essential category stays "missing" until an entered item of
that category exists in the route (an open payable whose counterparty or description the ledger's own keyword rules
file under rent, salary or tax). Whether a person may also answer "we have none of this" is an open design point:
today no such answer exists, so the category stays missing until an item is entered.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from app.services.ingest.categories import _guess_category
from app.services.tax_calendar import classify_tax_payment

ESSENTIALS: tuple[str, ...] = ("rent", "payroll", "tax")
LABELS_TR: dict[str, str] = {"rent": "kira", "payroll": "maaş", "tax": "vergi"}


def essential_category(counterparty: str | None, description: str | None) -> str | None:
    """"rent" | "payroll" | "tax" when the item is one of them, else None (the ledger's own keyword rules)."""
    text = f"{counterparty or ''} {description or ''}".strip()
    if not text:
        return None
    if classify_tax_payment(counterparty, description) is not None:
        return "tax"
    return {"rent": "rent", "salary": "payroll", "tax": "tax", "tax_payment": "tax"}.get(_guess_category(text, "expense"))


def missing_essentials(entered_payables: Iterable[Any]) -> list[str]:
    """The essential categories (in `ESSENTIALS` order) with no entered payable among `entered_payables`."""
    have = {essential_category(getattr(p, "counterparty", None), getattr(p, "description", None)) for p in entered_payables}
    return [c for c in ESSENTIALS if c not in have]


def missing_phrase_tr(missing: Iterable[str]) -> str:
    """"kira, maaş ve vergi" (the missing categories as one phrase); empty when none."""
    names = [LABELS_TR[c] for c in ESSENTIALS if c in set(missing)]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " ve " + names[-1]
