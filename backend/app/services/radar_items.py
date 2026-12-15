"""The radar's row (`RadarItem`) and how far its figure can be trusted (`KNOWN`/`ESTIMATED`/`ASSUMED`).

Split out of `cash_radar` so the modules that build rows (`radar_obligations`) and the radar itself share one
definition without importing each other.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

# How an item's date and amount are known. `known`: a document with a due date.
# `estimated`: inferred from history (recurring, tax, a customer's usual delay).
# `assumed`: placed by a rule, not by evidence (overdue payable in week 1, an approved
# plan change taken as the date). The radar's arithmetic is the same for all three;
# the basis only says how far each figure can be trusted.
KNOWN = "known"
ESTIMATED = "estimated"
ASSUMED = "assumed"


@dataclass(frozen=True)
class RadarItem:
    id: str
    counterparty: str | None
    description: str | None
    amount_cents: int
    due_date: str | None
    expected_date: str
    delay_days: int  # measured lateness applied; 0 when none is known
    is_overdue: bool
    instrument: str = "invoice"  # invoice | cheque | promissory_note | recurring | tax
    rescheduled: bool = False  # an approved plan change moved this payment off its document date
    basis: str = KNOWN  # known | estimated | assumed
    basis_reason: str = "document_due_date"  # machine-readable; see `_basis_of` and the projections
    basis_inputs: dict[str, Any] = field(default_factory=dict)  # what the estimate was computed from
    rules_verified: bool | None = None  # tax rows only: due-day rules checked against the official text
    # One obligation, one row: every source that says this payment ("açık fatura", "ekstredeki düzenli ödeme",
    # "vergi takvimi"). More than one means the sources were the same obligation and were merged into this row.
    sources: list[str] = field(default_factory=list)
    # Rows that may be the same payment but could not be decided (both are counted): their ids, and why.
    possible_duplicate_of: list[str] = field(default_factory=list)
    duplicate_note: str | None = None


def week_index(expected: date, anchor: date) -> int:
    """The radar week (0-based) a day falls in: week 0 is the anchor through anchor+6, week 1 starts at anchor+7.

    A payment dated before the anchor gives a negative index; callers place those (overdue) themselves."""
    return (expected - anchor).days // 7
