"""Rent, payroll and statutory tax in the 13-week radar: ONE obligation, ONE row.

Three sources can say the same payment:

- a payment found again and again in the company's own statements (`recurring_obligations`: "ekstredeki düzenli ödeme"),
- the statutory calendar (`tax_calendar`: "vergi takvimi"), whose amount is the median of the very same statement
  payments, so a company's SGK / KDV / Muhtasar payments appear in both,
- an open payable invoice (`OpenItem`: "açık fatura") for the rent or the supplier the statements already show.

The rule (stated on the row, so the owner can read it):

1. Same kind (the tax kind a statement payment names, or the same counterparty for an invoice), dates within
   `PAIR_DAYS` days of each other, exactly ONE candidate on each side, and amounts within `AMOUNT_TOLERANCE`
   of each other: it is the same obligation and is counted once.
2. A tax: the amount the company's own statements show (the recurring payment: the recent months), the
   calendar's due date (a rule with a legal source). An invoice: the invoice itself (a document with its own
   amount and day); the statement payment only confirms it.
3. Anything else that looks like the same payment (same kind and the same month, but more than one candidate,
   or amounts that differ, or dates further apart) is NOT merged and NOT dropped: both rows are counted and
   each is flagged "Aynı ödeme olabilir — siz karar verin", naming the other.

`sources` on a row lists every source that was merged into it. Nothing is guessed: a pair that cannot be
decided stays two rows.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.radar_items import ESTIMATED, RadarItem, week_index
from app.services.recurring_obligations import (
    AMOUNT_TOLERANCE,
    RecurringProjection,
    detect_recurring_obligations,
    project_recurring_obligations,
    recurrence_key,
)
from app.services.tax_calendar import (
    TaxObligationProjection,
    classify_tax_payment,
    project_tax_obligations,
)

HORIZON_WEEKS = 13
PAIR_DAYS = 10
SRC_STATEMENT = "ekstredeki düzenli ödeme"
SRC_CALENDAR = "vergi takvimi"
SRC_INVOICE = "açık fatura"
DUPLICATE_NOTE = "Aynı ödeme olabilir — siz karar verin."
MERGE_RULE = (
    "Aynı tür, 10 gün içinde, tek aday ve %15 içinde tutar: tek ödeme sayıldı. Vergide tutar ekstredeki düzenli "
    "ödemeden, tarih vergi takviminden; faturada fatura esas alındı."
)

L = TypeVar("L")
R = TypeVar("R")


def amounts_close(a: int, b: int) -> bool:
    return abs(a - b) <= AMOUNT_TOLERANCE * max(a, b)


def _related(a: date, b: date) -> bool:
    """Close enough to be the same payment: within `PAIR_DAYS` days, or in the same calendar month."""
    return abs((a - b).days) <= PAIR_DAYS or (a.year, a.month) == (b.year, b.month)


def pair_up(
    lefts: list[L],
    rights: list[R],
    *,
    same_kind: Callable[[L, R], bool],
    date_of: tuple[Callable[[L], date], Callable[[R], date]],
    amount_of: tuple[Callable[[L], int], Callable[[R], int]],
) -> tuple[list[tuple[L, R]], list[tuple[L, R]]]:
    """(merged, undecided): the pairs that are one obligation, and the pairs that might be but cannot be told.

    A pair is merged only when each side has exactly one candidate within `PAIR_DAYS` days and the amounts are
    within the tolerance (a same-month row further away does not make a candidate). A related pair that is not
    merged, and whose rows no merge used, is undecided."""
    pairs = [
        (i, j)
        for i, left in enumerate(lefts)
        for j, right in enumerate(rights)
        if same_kind(left, right) and _related(date_of[0](left), date_of[1](right))
    ]

    def days(i: int, j: int) -> int:
        return abs((date_of[0](lefts[i]) - date_of[1](rights[j])).days)

    near = [(i, j) for i, j in pairs if days(i, j) <= PAIR_DAYS]
    merged: list[tuple[L, R]] = []
    used_l: set[int] = set()
    used_r: set[int] = set()
    for i, j in near:
        alone = sum(1 for a, _ in near if a == i) == 1 and sum(1 for _, b in near if b == j) == 1
        if alone and amounts_close(amount_of[0](lefts[i]), amount_of[1](rights[j])):
            merged.append((lefts[i], rights[j]))
            used_l.add(i)
            used_r.add(j)
    # Related but not settled: a merged row is done with; the rest is a question for the owner.
    undecided = [(lefts[i], rights[j]) for i, j in pairs if i not in used_l and j not in used_r]
    return merged, undecided


@dataclass(frozen=True)
class ProjectedObligations:
    recurring_cents: int
    tax_cents: int
    recurring_seen: bool  # statements showed at least one recurring payment (before any merge)
    tax_seen: bool  # the company has paid at least one tax or SGK kind


def _flag(other_ids: list[str]) -> dict[str, Any]:
    return {"possible_duplicate_of": sorted(set(other_ids)), "duplicate_note": DUPLICATE_NOTE}


def _recurring_item(r: RecurringProjection, extra: dict[str, Any]) -> RadarItem:
    return RadarItem(
        id=r.id,
        counterparty=r.counterparty,
        description=r.description,
        amount_cents=r.amount_cents,
        due_date=r.expected_date.isoformat(),
        expected_date=r.expected_date.isoformat(),
        delay_days=0,
        is_overdue=False,
        instrument="recurring",
        basis=ESTIMATED,
        basis_reason="recurring_median",
        basis_inputs={
            "months_observed": r.evidence_count,
            "median_cents": r.amount_cents,
            "day_of_month": r.expected_date.day,
        },
        sources=[SRC_STATEMENT],
        **extra,
    )


def _tax_item(
    t: TaxObligationProjection, extra: dict[str, Any], merged_with: RecurringProjection | None = None
) -> RadarItem:
    inputs: dict[str, Any] = {
        "payments_observed": t.observed_payments,
        "median_cents": t.amount_cents,
        "tax_type": t.tax_type,
        # Where the due day was read, so the screen can say it (tax_rules.py).
        "rule_key": t.rule_key,
        "rule_source": t.rule_source_label,
        "rule_source_url": t.rule_source_url,
        "rule_checked_on": t.rule_checked_on,
    }
    amount, reason, sources = t.amount_cents, "tax_historical_median", [SRC_CALENDAR]
    if merged_with is not None:
        # One obligation seen twice: the statement amount (recent months) on the calendar's due date.
        amount, reason, sources = merged_with.amount_cents, "tax_statement_amount_calendar_date", [SRC_STATEMENT, SRC_CALENDAR]
        inputs |= {
            "median_cents": merged_with.amount_cents,
            "months_observed": merged_with.evidence_count,
            "calendar_median_cents": t.amount_cents,
            "statement_payment_day": merged_with.expected_date.day,
            "merged_ids": [merged_with.id, t.id],
            "merge_rule": MERGE_RULE,
        }
    return RadarItem(
        id=t.id,
        counterparty="SGK" if t.tax_type == "sgk" else "GİB",  # social security is not the tax office: each line names its own
        description=t.title,
        amount_cents=amount,
        due_date=t.expected_date.isoformat(),
        expected_date=t.expected_date.isoformat(),
        delay_days=0,
        is_overdue=False,
        instrument="tax",
        basis=ESTIMATED,
        basis_reason=reason,
        basis_inputs=inputs,
        rules_verified=t.due_rules_verified,
        sources=sources,
        **extra,
    )


def _tax_kind(r: RecurringProjection) -> str | None:
    return classify_tax_payment(r.counterparty, r.description)


def resolve_tax_overlap(
    recurring: list[RecurringProjection], tax: list[TaxObligationProjection]
) -> tuple[list[tuple[RecurringProjection, TaxObligationProjection]], dict[str, list[str]]]:
    """(merged pairs, flags): a recurring payment that names a tax kind against the calendar's entry of that kind.

    `flags` maps a projection id to the ids of the projections on the other side it may duplicate."""
    taxish = [r for r in recurring if _tax_kind(r) is not None]
    merged, undecided = pair_up(
        taxish,
        tax,
        same_kind=lambda r, t: _tax_kind(r) == t.tax_type,
        date_of=(lambda r: r.expected_date, lambda t: t.expected_date),
        amount_of=(lambda r: r.amount_cents, lambda t: t.amount_cents),
    )
    flags: dict[str, list[str]] = {}
    for r, t in undecided:
        flags.setdefault(r.id, []).append(t.id)
        flags.setdefault(t.id, []).append(r.id)
    return merged, flags


def _same_party(r: RecurringProjection, item: RadarItem) -> bool:
    mine = recurrence_key(item.counterparty, None)
    return bool(mine) and mine in (recurrence_key(r.counterparty, None), r.key)


def resolve_invoice_overlap(
    recurring: list[RecurringProjection], invoices: list[RadarItem]
) -> tuple[list[tuple[RecurringProjection, RadarItem]], dict[str, list[str]]]:
    """A recurring statement payment against an open payable of the same counterparty (rent, payroll, a supplier)."""
    merged, undecided = pair_up(
        recurring,
        invoices,
        same_kind=_same_party,
        date_of=(lambda r: r.expected_date, lambda i: date.fromisoformat(i.expected_date)),
        amount_of=(lambda r: r.amount_cents, lambda i: i.amount_cents),
    )
    flags: dict[str, list[str]] = {}
    for r, i in undecided:
        flags.setdefault(r.id, []).append(i.id)
        flags.setdefault(i.id, []).append(r.id)
    return merged, flags


def _update_week(payables: list[list[RadarItem]], item_id: str, change: Callable[[RadarItem], RadarItem]) -> None:
    for week in payables:
        for k, entry in enumerate(week):
            if entry.id == item_id:
                week[k] = change(entry)
                return


def _merge_invoices(
    payables: list[list[RadarItem]], recurring: list[RecurringProjection], flags: dict[str, list[str]]
) -> list[RecurringProjection]:
    """Recurring payments (not a tax) against the open payables: a merged one is dropped (the invoice carries both
    sources), an undecided one is flagged on both rows. Returns the recurring payments that stay."""
    invoices = [e for week in payables for e in week if e.instrument not in ("recurring", "tax")]
    merged, inv_flags = resolve_invoice_overlap([r for r in recurring if _tax_kind(r) is None], invoices)
    for r, inv in merged:
        _update_week(
            payables,
            inv.id,
            lambda e, r=r: replace(
                e,
                sources=[SRC_INVOICE, SRC_STATEMENT],
                basis_inputs={**e.basis_inputs, "statement_median_cents": r.amount_cents, "merge_rule": MERGE_RULE},
            ),
        )
    gone = {r.id for r, _ in merged}
    invoice_ids = {i.id for i in invoices}
    for key, others in inv_flags.items():
        if key in invoice_ids:
            _update_week(payables, key, lambda e, o=others: replace(e, **_flag(o)))
        else:
            flags[key] = others
    return [r for r in recurring if r.id not in gone]


def _place(payables: list[list[RadarItem]], item: RadarItem, anchor: date) -> bool:
    idx = week_index(date.fromisoformat(item.expected_date), anchor)
    if 0 <= idx < HORIZON_WEEKS:
        payables[idx].append(item)
        return True
    return False


async def projected_obligations(
    db: AsyncSession, org_id: str, anchor: date, currency: str, payables: list[list[RadarItem]]
) -> ProjectedObligations:
    """Add the recurring and tax rows to `payables` (one list per week), each obligation once."""
    obligations = await detect_recurring_obligations(db, org_id, currency)
    recurring = project_recurring_obligations(obligations, anchor, HORIZON_WEEKS)
    tax = await project_tax_obligations(db, org_id, anchor, HORIZON_WEEKS, currency)

    merged_tax, flags = resolve_tax_overlap(recurring, tax)
    partner_of = {t.id: r for r, t in merged_tax}
    merged_ids = {r.id for r, _ in merged_tax}
    remaining = _merge_invoices(payables, [r for r in recurring if r.id not in merged_ids], flags)

    recurring_cents = tax_cents = 0
    for r in remaining:
        item = _recurring_item(r, _flag(flags[r.id]) if r.id in flags else {})
        recurring_cents += item.amount_cents if _place(payables, item, anchor) else 0
    for t in tax:
        item = _tax_item(t, _flag(flags[t.id]) if t.id in flags else {}, partner_of.get(t.id))
        tax_cents += item.amount_cents if _place(payables, item, anchor) else 0
    return ProjectedObligations(recurring_cents, tax_cents, bool(recurring), bool(tax))
