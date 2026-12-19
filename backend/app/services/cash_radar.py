"""Nakit Radarı: the next 13 weeks of open invoices against the last proven balance.

Plan v9 §K1 / Plan v10 §4 (O3) / Plan v11 Faz 2:
Deterministic, and only from what the company's documents say:

- Starting cash is the balance the latest bank statement closes on, and only
  when its running balances chain (`app.services.bank_balance`).
- Receivables land on their due date, moved by how late that customer really
  paid before (`reconciliation.payment_behaviour`); payables on their due date.
- What the documents do not date is not placed. A receivable still unpaid after
  its expected day has no day we could believe, so it is reported, not counted.
  An overdue payable is owed now, so it is counted in week 1.
- Recurring obligations (rent, payroll) are detected from past cash movements (≥3 months)
  and projected deterministically (`app.services.recurring_obligations`).
- Official statutory tax & SGK liabilities are projected from official calendar
  schedules (`app.services.tax_calendar`).
- Cheques & promissory notes are recognized directly via OpenItem.instrument.
- `not_included` dynamically lists only what cannot yet be derived from documents.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.clock import business_today
from app.core.currency_totals import (
    DEFAULT_BASE,
    currency_notes,
    fmt_money,
    normalise,
)
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services.bank_accounts import proven_balances
from app.services.bank_balance import aged_basis, balance_age
from app.services.briefing_held import held_line as _held_line
from app.services.briefing_references import item_ref
from app.services.company_runway import company_runway
from app.services.essential_obligations import missing_essentials as _missing_essentials
from app.services.gap_proposals import (
    collection_action,
    collection_candidates,
    driver_sentence,
    financing_action,
    payment_action,
)
from app.services.held_open_invoices import held_open_invoices
from app.services.payment_plan import effective_dates
from app.services.radar_cheques import cheque_cents, cheque_route
from app.services.radar_currency import other_currency_projections
from app.services.radar_held import BasisSplit, HeldDocuments, held_documents
from app.services.radar_inflow_scope import inflow_scope, overdue_line
from app.services.radar_items import ASSUMED, ESTIMATED, KNOWN, RadarItem, week_index
from app.services.radar_obligations import projected_obligations
from app.services.radar_runway_note import annotate_runway
from app.services.radar_verdict import STALE, cash_verdict
from app.services.reconciliation import payment_behaviour

HORIZON_WEEKS = 13
RECEIVABLE = "receivable"

NOT_INCLUDED_DEFAULT = (
    "Kira, maaş gibi düzenli ödemeler",
    "Vergi ve SGK yükümlülükleri",
    "Çek ve senetler",
)


def _fmt(cents: int, currency: str | None = None) -> str:
    """An amount as the Turkish text around it writes it: ₺1.234,56 for lira, 1.234,56 USD otherwise."""
    return fmt_money(cents, currency)


def _split(items: list[RadarItem]) -> BasisSplit:
    totals = {KNOWN: 0, ESTIMATED: 0, ASSUMED: 0}
    for it in items:
        totals[it.basis] += it.amount_cents
    return BasisSplit(totals[KNOWN], totals[ESTIMATED], totals[ASSUMED])


@dataclass(frozen=True)
class OpeningCash:
    """The balance the radar starts from, and how old it is."""

    balance_cents: int
    as_of: str  # the statement's closing date
    age_days: int  # anchor date minus as_of, never negative
    stale: bool  # age_days is over `stale_after_days`
    stale_after_days: int
    source_job_id: str | None
    source_filename: str | None
    # "known", or "assumed" when the proof is thin (a statement with one or two balance steps) or the
    # accounts are not certain; `basis_note` says why. `accounts`: the latest proven balance of each
    # account in the radar's currency that the starting cash adds up, each with its own date.
    basis: str = "known"
    basis_note: str | None = None
    accounts: list[dict[str, Any]] = field(default_factory=list)
    # True when statements nothing links or separates were found: only the newest balance is used
    # (`identity_note` says so) and the owner is asked whether they are one account.
    identity_uncertain: bool = False
    identity_note: str | None = None
    # Accounts of the radar's currency whose last statement is too old against the freshest one (`bank_accounts.split_stale`):
    # NOT in `balance_cents`, listed with their own date and balance. {name, as_of, balance_cents, currency, age_days}.
    left_out: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class RadarWeek:
    week: int
    start_date: str
    end_date: str
    inflow_cents: int
    outflow_cents: int
    net_cents: int
    # The balance when the starting cash is known; otherwise movement since the anchor.
    end_balance_cents: int
    receivables: list[dict[str, Any]]
    payables: list[dict[str, Any]]
    inflow_basis: BasisSplit
    outflow_basis: BasisSplit
    # Cheques and notes a person entered, inside inflow/outflow above; and the balance if no received cheque is collected.
    cheque_inflow_cents: int = 0
    cheque_outflow_cents: int = 0
    end_balance_without_cheques_cents: int = 0


@dataclass(frozen=True)
class Shortfall:
    week: int
    week_start: str
    week_end: str
    shortfall_cents: int  # the lowest the balance goes, below zero
    driver: str
    actions: list[dict[str, Any]]
    lowest_week: int = 0  # the week whose END balance is the lowest (`shortfall_cents`); `week` is where it first goes below zero
    lowest_week_start: str = ""
    lowest_week_end: str = ""


@dataclass(frozen=True)
class CashRadar:
    anchor_date: str
    starting_cash_cents: int | None
    starting_cash_as_of: str | None
    weeks: list[RadarWeek]
    shortfall: Shortfall | None
    overdue_receivables: list[dict[str, Any]]
    overdue_payables_cents: int
    undated_receivables_cents: int
    undated_payables_cents: int
    beyond_horizon_cents: int
    other_currency_items: int
    not_included: list[str]
    recurring_payables_cents: int = 0
    tax_obligations_cents: int = 0
    opening_cash: OpeningCash | None = None
    held_documents: HeldDocuments | None = None
    awaiting_decision: Any = None  # AwaitingDecisions: both queues of waiting decisions, one block
    # The currency every figure above is in (`core/currency_totals.effective_base`, the same one the P&L
    # uses), how it was decided, and what was left out: open items in any other currency, listed with their
    # own currency and totals, never converted.
    currency: str = "TRY"
    base_state: str = "confirmed"
    other_currency_totals: list[dict[str, Any]] = field(default_factory=list)
    # Bank balances the starting cash does not hold: other currencies (listed, never converted) and
    # statements whose balance could not be proven (named with the reason).
    other_currency_balances: list[dict[str, Any]] = field(default_factory=list)
    unproven_statements: list[dict[str, Any]] = field(default_factory=list)
    # "Bu ekstreler aynı banka hesabına mı ait?": pairs of proven statements nothing links or separates.
    account_questions: list[dict[str, Any]] = field(default_factory=list)
    # The measured runway (`services.runway`, the forecast's own computation) or why there is none.
    runway: dict[str, Any] | None = None
    # "guncelleniyor" while an upload's ledger write is running, "takildi" when it is owed but stuck, else None.
    # Set by the API (one query per request), not by the computation.
    ledger_update: str | None = None
    # What the inflows are (`radar_inflow_scope`): said wherever a gap or a negative week is stated.
    inflow_scope: dict[str, Any] | None = None
    # What the radar may say about this week's cash (`radar_verdict`): no_balance | stale | gap | clear.
    verdict: dict[str, Any] = field(default_factory=dict)
    # Open invoices uploaded but held for the "who pays whom?" answer (`held_open_invoices`): in no figure, and said.
    held_open_invoices: dict[str, Any] | None = None
    # What the entered cheques change in the route (`radar_cheques.cheque_route`); None when none falls in the weeks.
    cheque_route: dict[str, Any] | None = None
    # Open invoices a bank movement may have paid (a proposal nobody answered): shown and named, and still counted in
    # every figure until a person confirms the match. `bank_matched_line` says it in one sentence; `week` is the radar
    # week (0-based) the amount is counted in, None when it is in no week (undated, overdue receivable, beyond).
    bank_matched: list[dict[str, Any]] = field(default_factory=list)
    bank_matched_line: str | None = None
    # Invoices, cheques and notes a person entered that fall in the 13 weeks (the history-derived rent, payroll and tax
    # rows are not counted): 0 means the weeks hold only what the statement history suggests.
    entered_items: int = 0
    missing_essentials: list[str] = field(default_factory=list)  # rent / payroll / tax with no entered item
    # Why there is no radar ("hesaplanamadı: ..."), when it could not be computed; None otherwise (`cash_radar_unavailable`).
    unavailable: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _opening_cash(balance: dict[str, Any] | None, anchor: date) -> OpeningCash | None:
    if balance is None:
        return None
    as_of = date.fromisoformat(str(balance["date"])[:10])
    limit = get_settings().radar_balance_stale_after_days
    age, stale = balance_age(as_of.isoformat(), anchor, limit)
    basis, aged_note = aged_basis(balance.get("basis"), None, age, as_of.isoformat())
    notes = {a["basis_note"] for a in balance.get("accounts") or [] if a.get("basis_note")} | ({aged_note} if aged_note else set())
    return OpeningCash(
        balance_cents=balance["balance_cents"],
        as_of=as_of.isoformat(),
        age_days=age,
        stale=stale,
        stale_after_days=limit,
        source_job_id=balance.get("job_id"),
        source_filename=balance.get("filename"),
        basis=basis,
        basis_note="; ".join(sorted(notes)) or None,
        accounts=[dict(a) for a in balance.get("accounts") or []],
        identity_uncertain=bool(balance.get("uncertain")),
        identity_note=balance.get("identity_note"),
        left_out=[
            {**a, "age_days": balance_age(a["as_of"], anchor, limit)[0]} for a in balance.get("left_out") or []
        ],
    )


def _basis_of(
    due: date, receivable: bool, delay: int, rescheduled: bool, expected: date, anchor: date
) -> tuple[str, str, dict[str, Any]]:
    """Why an open item sits where it does: (basis, reason, inputs)."""
    if (not receivable) and expected < anchor:
        # Owed now, but the documents give no day it will really be paid.
        return ASSUMED, "overdue_payable_placed_in_week_1", {"due_date": due.isoformat()}
    if rescheduled:
        return ASSUMED, "payment_plan_change_taken_as_date", {
            "document_due_date": due.isoformat(),
            "planned_date": expected.isoformat(),
        }
    if delay > 0:
        return ESTIMATED, "customer_average_delay", {"average_delay_days": delay}
    return KNOWN, "document_due_date", {}


def _weeks_from(anchor: date) -> list[tuple[date, date]]:
    return [
        (anchor + timedelta(days=7 * i), anchor + timedelta(days=7 * i + 6))
        for i in range(HORIZON_WEEKS)
    ]


def _refs(item: RadarItem, direction: str, currency: str) -> list[dict[str, Any]]:
    """The open item an action is about; a projected rent or tax line is not an open item, so it names none."""
    return [] if item.instrument in ("recurring", "tax") else [item_ref(asdict(item), direction, currency)]


def _actions(
    week: int, lowest: tuple[int, int], collect: list[RadarItem], pay: list[RadarItem], currency: str = DEFAULT_BASE
) -> list[dict[str, Any]]:
    """What can be said about the gap: real money, no invented terms, and each sentence only for the kind
    of item it fits (`services.gap_proposals` is the table). `lowest` is (deepest balance, its week index)."""
    actions: list[dict[str, Any]] = []
    if candidates := collection_candidates(collect):
        top = max(candidates, key=lambda r: r.amount_cents)
        actions.append(
            {
                **collection_action(top, week, _fmt(top.amount_cents, currency)),
                "amount_cents": top.amount_cents,
                "items": _refs(top, "receivable", currency),
            }
        )
    if pay:
        top = max(pay, key=lambda p: p.amount_cents)
        actions.append(
            {
                **payment_action(top, week, _fmt(top.amount_cents, currency), top.expected_date),
                "amount_cents": top.amount_cents,
                "items": _refs(top, "payable", currency),
            }
        )
    actions.append(financing_action(week, lowest[1] + 1, _fmt(-lowest[0], currency), -lowest[0]))
    return actions


def _bank_matched_line(matched: list[dict[str, Any]], currency: str) -> str | None:
    """One sentence for invoices with an unanswered bank match: count, amounts by direction, and what it did to the figures."""
    if not matched:
        return None
    inflow = sum(m["amount_cents"] for m in matched if m["direction"] == RECEIVABLE)
    outflow = sum(m["amount_cents"] for m in matched if m["direction"] != RECEIVABLE)
    parts = [x for x in (
        f"{_fmt(inflow, currency)} alacak" if inflow else "", f"{_fmt(outflow, currency)} borç" if outflow else "") if x]
    return (
        f"Bankada eşleşen ödeme var: {len(matched)} faturanın ({' ve '.join(parts)}) bir banka hareketiyle "
        "eşleşme önerisi bekliyor. Bu tutarlar haftalarda hâlâ sayılıyor; ödeme banka bakiyesinde zaten olabileceği için "
        "iki kez sayılmış olabilirler. Eşleşmeyi onaylarsanız haftalardan çıkarılırlar; reddederseniz sayılmaya devam eder."
    )


async def compute_cash_radar(
    db: AsyncSession,
    org_id: str,
    anchor_date: date | None = None,
) -> CashRadar:
    """The 13 weeks from `anchor_date` (today, UTC, by default)."""
    anchor = anchor_date or business_today()
    ranges = _weeks_from(anchor)
    horizon_end = ranges[-1][1]
    from app.services.ledger import effective_base_of

    effective = await effective_base_of(db, org_id)
    cur = effective.run_currency or DEFAULT_BASE
    balances = await proven_balances(db, org_id, cur, today=anchor)
    balance = balances["opening"]
    moved = await effective_dates(db, org_id)
    delays = {
        (d["counterparty"], d["direction"]): max(0, round(d["average_delay_days"]))
        for d in await payment_behaviour(db, org_id)
    }
    items = (
        (
            await db.execute(
                select(OpenItem)
                .where(OpenItem.org_id == org_id, OpenItem.status == "open")
                .order_by(OpenItem.due_date, OpenItem.issue_date)
            )
        )
        .scalars()
        .all()
    )

    proposed: dict[str, list[OpenItemMatch]] = {}
    for m in (await db.execute(
        select(OpenItemMatch).where(OpenItemMatch.org_id == org_id, OpenItemMatch.status == "proposed")
    )).scalars():
        proposed.setdefault(m.open_item_id, []).append(m)
    bank_matched: list[dict[str, Any]] = []

    receivables: list[list[RadarItem]] = [[] for _ in ranges]
    payables: list[list[RadarItem]] = [[] for _ in ranges]
    overdue_receivables: list[dict[str, Any]] = []
    overdue_payables = overdue_payable_count = undated_rec = undated_pay = beyond = other_currency = 0
    foreign_items: dict[str, dict[str, int]] = {}
    has_cheques = False

    for item in items:
        remaining = item.amount_cents - item.paid_cents
        if remaining <= 0:
            continue
        if normalise(item.currency) != cur:
            other_currency += 1  # counted, never converted at a rate we chose
            slot = foreign_items.setdefault(normalise(item.currency), {"receivable_cents": 0, "payable_cents": 0, "count": 0})
            slot["receivable_cents" if item.direction == RECEIVABLE else "payable_cents"] += remaining
            slot["count"] += 1
            continue
        if item.instrument in ("cheque", "promissory_note"):
            has_cheques = True
        bank_row: dict[str, Any] | None = None
        if mine := proposed.get(item.id):
            # A bank movement may have paid this invoice, but nobody has answered: a proposal changes no figure. The
            # invoice stays in the weeks exactly as before and is listed here, named, so the owner can confirm or reject.
            matched = sum(int(m.amount_cents) for m in mine)
            bank_row = {
                "id": item.id, "counterparty": item.counterparty, "document_id": item.document_id,
                "direction": item.direction, "amount_cents": min(matched, remaining), "currency": cur,
                "matched_on": max(m.matched_on for m in mine).isoformat(),
                "due_date": item.due_date.isoformat() if item.due_date else None, "match_ids": [m.id for m in mine],
                "week": None,
            }
            bank_matched.append(bank_row)

        receivable = item.direction == RECEIVABLE
        if item.due_date is None:
            if receivable:
                undated_rec += remaining
            else:
                undated_pay += remaining
            continue
        delay = delays.get((item.counterparty or "", item.direction), 0) if receivable else 0
        expected = item.due_date + timedelta(days=delay)
        rescheduled = (not receivable) and item.id in moved
        if rescheduled:
            expected = moved[item.id]
        basis, basis_reason, basis_inputs = _basis_of(
            item.due_date, receivable, delay, rescheduled, expected, anchor
        )
        entry = RadarItem(
            id=item.id,
            counterparty=item.counterparty,
            description=item.description,
            amount_cents=remaining,
            due_date=item.due_date.isoformat(),
            expected_date=expected.isoformat(),
            delay_days=delay,
            is_overdue=expected < anchor,
            instrument=item.instrument,
            rescheduled=rescheduled,
            basis=basis,
            basis_reason=basis_reason,
            basis_inputs=basis_inputs,
        )
        if expected > horizon_end:
            beyond += remaining
        elif expected < anchor and receivable:
            overdue_receivables.append(asdict(entry))
        elif expected < anchor:
            overdue_payables += remaining
            overdue_payable_count += 1
            payables[0].append(entry)
            if bank_row is not None:
                bank_row["week"] = 0
        else:
            index = week_index(expected, anchor)
            (receivables if receivable else payables)[index].append(entry)
            if bank_row is not None:
                bank_row["week"] = index

    # Documents a person entered or uploaded (invoices, cheques) that fall in a week: counted BEFORE the obligations that
    # the statement history suggests (rent, payroll, tax) are added, so "nothing was entered" can be said as such.
    entered_items = sum(len(w) for w in receivables) + sum(len(w) for w in payables)
    missing_essentials = _missing_essentials(p for week in payables for p in week)
    # Rent, payroll and the statutory tax calendar, one row per obligation (`radar_obligations`).
    projected = await projected_obligations(db, org_id, anchor, cur, payables)
    total_recurring_cents, total_tax_cents = projected.recurring_cents, projected.tax_cents

    # Dynamic not_included list
    not_included: list[str] = []
    if not projected.recurring_seen:
        not_included.append("Kira, maaş gibi düzenli ödemeler")
    if not projected.tax_seen:
        not_included.append("Vergi ve SGK yükümlülükleri")
    if not has_cheques:
        not_included.append("Çek ve senetler")
    from app.services.awaiting_decisions import block
    from app.services.held_rows import pending_count

    waiting = await pending_count(db, org_id)
    if waiting:
        # Extracted rows a person has not yet accepted: not in any figure here.
        not_included.append(f"{waiting} kayıt incelemenizi bekliyor")
    left_out = (balance or {}).get("left_out") or []
    if left_out:
        # Accounts whose last statement is too old are in no figure: said by name, and a below-zero one said as such.
        names = ", ".join(str(a.get("name") or "adsız hesap") for a in left_out)
        below = sum(1 for a in left_out if int(a.get("balance_cents") or 0) < 0)
        not_included.append(
            f"{len(left_out)} hesap güncel olmadığı için kasaya eklenmedi: {names}"
            + (f" ({below} tanesinin son bilinen bakiyesi eksi)" if below else "")
        )
    for code, v in (await other_currency_projections(db, org_id, cur, anchor, HORIZON_WEEKS)).items():
        foreign_items.setdefault(code, {"receivable_cents": 0, "payable_cents": 0, "count": 0}).update(v)
    not_included.extend(currency_notes(effective.state, cur, foreign_items))
    from app.services.briefing_promises import radar_line

    if promised := await radar_line(db, org_id):  # said, not counted: the radar never takes a promised day
        not_included.append(promised)
    held = await held_documents(db, org_id, anchor, ranges, cur)
    if held is not None:
        not_included.append(_held_line(held, cur))

    weeks: list[RadarWeek] = []
    running = balance["balance_cents"] if balance else 0
    running_without = running  # the same route if no received cheque is collected (`radar_cheques`)
    lowest: tuple[int, int] | None = None  # (balance, week index)
    first_gap: int | None = None
    for i, (start, end) in enumerate(ranges):
        inflow = sum(r.amount_cents for r in receivables[i])
        outflow = sum(p.amount_cents for p in payables[i])
        running += inflow - outflow
        cheque_in, cheque_out = cheque_cents(receivables[i]), cheque_cents(payables[i])
        running_without += inflow - cheque_in - outflow
        if balance and running < 0:
            first_gap = i if first_gap is None else first_gap
            lowest = (running, i) if lowest is None or running < lowest[0] else lowest
        weeks.append(
            RadarWeek(
                week=i + 1,
                start_date=start.isoformat(),
                end_date=end.isoformat(),
                inflow_cents=inflow,
                outflow_cents=outflow,
                net_cents=inflow - outflow,
                end_balance_cents=running,
                receivables=[asdict(r) for r in receivables[i]],
                payables=[asdict(p) for p in payables[i]],
                inflow_basis=_split(receivables[i]),
                outflow_basis=_split(payables[i]),
                cheque_inflow_cents=cheque_in,
                cheque_outflow_cents=cheque_out,
                end_balance_without_cheques_cents=running_without,
            )
        )
    route_with_cheques = cheque_route(
        balance is not None, [w.end_balance_cents for w in weeks], [w.end_balance_without_cheques_cents for w in weeks],
        [w.cheque_inflow_cents for w in weeks], [w.cheque_outflow_cents for w in weeks],
    )

    shortfall: Shortfall | None = None
    if first_gap is not None and lowest is not None:
        amount = -lowest[0]
        pays = payables[first_gap]
        top = max(pays, key=lambda p: p.amount_cents) if pays else None
        driver = driver_sentence(top, first_gap + 1, _fmt(top.amount_cents, cur) if top else "", not any(receivables))
        collect = [r for week in receivables[first_gap + 1 :] for r in week]
        shortfall = Shortfall(
            week=first_gap + 1,
            week_start=ranges[first_gap][0].isoformat(),
            week_end=ranges[first_gap][1].isoformat(),
            shortfall_cents=amount,
            driver=driver,
            actions=_actions(first_gap + 1, lowest, collect, pays, cur),
            lowest_week=lowest[1] + 1,
            lowest_week_start=ranges[lowest[1]][0].isoformat(),
            lowest_week_end=ranges[lowest[1]][1].isoformat(),
        )

    opening_cash = _opening_cash(balance, anchor)
    held_invoices = await held_open_invoices(db, org_id)
    verdict = cash_verdict(
        balance["balance_cents"] if balance else None, opening_cash, shortfall, entered_items, missing_essentials,
    )
    if verdict["state"] == STALE:
        # A week-end balance that starts from a past day's balance is no gap and no financing need: the proposals
        # sized by it go too (`radar_verdict.balance_figures`). The weeks keep their movements; the screens print them
        # as movements (`routeWeeks`), not as balances.
        shortfall = None
    return CashRadar(
        anchor_date=anchor.isoformat(),
        starting_cash_cents=balance["balance_cents"] if balance else None,
        starting_cash_as_of=balance["date"] if balance else None,
        weeks=weeks,
        shortfall=shortfall,
        overdue_receivables=overdue_receivables,
        overdue_payables_cents=overdue_payables,
        undated_receivables_cents=undated_rec,
        undated_payables_cents=undated_pay,
        beyond_horizon_cents=beyond,
        other_currency_items=other_currency,
        not_included=not_included,
        recurring_payables_cents=total_recurring_cents,
        tax_obligations_cents=total_tax_cents,
        opening_cash=opening_cash,
        verdict=verdict,
        entered_items=entered_items,
        missing_essentials=missing_essentials,
        other_currency_balances=balances["other_currencies"],
        unproven_statements=balances["excluded"],
        account_questions=balances["questions"],
        runway=annotate_runway(
            await company_runway(db, org_id, anchor, balances=balances),
            shortfall.week if shortfall else None,
            date.fromisoformat(shortfall.week_start) if shortfall else None,
            anchor,
            not any(receivables),
        ),
        held_documents=held,
        currency=cur,
        base_state=effective.state,
        other_currency_totals=[{"currency": c, **v} for c, v in sorted(foreign_items.items())],
        awaiting_decision=block(waiting, held, _held_line(held, cur) if held else ""),
        inflow_scope=inflow_scope(
            receivables, cur, held_invoices["count"] if held_invoices else 0,
            overdue_line(
                len(overdue_receivables), sum(r["amount_cents"] for r in overdue_receivables),
                overdue_payable_count, overdue_payables, cur,
            ),
        ),
        held_open_invoices=held_invoices,
        cheque_route=route_with_cheques,
        bank_matched=bank_matched,
        bank_matched_line=_bank_matched_line(bank_matched, cur),
    )
