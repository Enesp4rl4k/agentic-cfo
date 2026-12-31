"""Tax and social-security obligations for the Cash Radar.

Plan v10 §4 (O3), gaps G7 and G15.

What is projected, and from what:

- **Amounts** come only from this company's own bank history: the median of past
  cash payments *to the tax office or SGK* (see `_classify`). Nothing is taken from
  ledger balances and no rate is applied, so no figure is invented. A tax never
  seen in the bank history is not projected, and the radar says so.
- **Dates** follow the rule records in `app.services.tax_rules`, each with its legal
  basis, source URL and check date, and each marked verified or not. A due day on a
  Sunday or an official holiday (2026 and 2027 are recorded) moves to the next
  working day; a Saturday is moved too but that shift is marked unverified.
- A deadline that has plainly been **paid already** is not projected (`_already_paid`).
  The rule is narrow on purpose: a deadline hidden by mistake is worse than one counted
  twice, so every doubtful case stays in the radar.
  Per-period deadline extensions announced by GİB circular are not known here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.turkish import fold
from app.models.canonical_transaction import CanonicalTransaction, money_rows
from app.services.tax_rules import LAST_DAY, RULE_FOR_TAX_TYPE, TaxRule, next_working_day


@dataclass(frozen=True)
class TaxObligationProjection:
    id: str
    tax_type: str  # "kdv", "sgk", "muhtasar", "gecici_vergi"
    title: str
    amount_cents: int
    expected_date: date
    source_basis: str  # always "historical_cash_median"
    account_code: str | None = None
    due_rules_verified: bool = False  # this line's rule AND its holiday shift are verified
    observed_payments: int = 0  # past payments the median was taken over
    rule_key: str = ""
    rule_source_url: str = ""
    rule_source_label: str = ""
    rule_checked_on: str = ""  # ISO date the rule was last read against its source


# A payment is a tax payment only if it names the authority it went to. A word like
# "KDV" alone also appears in supplier payments ("KDV dahil") and "sigorta prim" in
# every insurance premium.
_AUTHORITY = ("vergi dairesi", "gib", "maliye", "tahakkuk", "beyanname", "vergi odeme")
_SGK = ("sgk", "sosyal guvenlik", "bagkur", "prim hizmet")
_NOT_A_TAX = ("dahil", "haric", "fatura")


def _classify(counterparty: str | None, description: str | None) -> str | None:
    text = fold(f"{counterparty or ''} {description or ''}")
    if any(w in text for w in _SGK):
        return "sgk"
    if not any(w in text for w in _AUTHORITY) or any(w in text for w in _NOT_A_TAX):
        return None
    if "gecici" in text:
        return "gecici_vergi"
    if "kdv" in text or "katma deger" in text:
        return "kdv"
    if "muhtasar" in text or "stopaj" in text:
        return "muhtasar"
    return None


classify_tax_payment = _classify  # public name: the radar asks it of a detected recurring payment

# When a past payment settles an upcoming deadline (see `_already_paid`).
# Paid at most this many days before the due date. Kept this short because a company that
# pays every return about a month late (25 November, 24 December, 23 January for a deadline
# on the 28th) looks exactly like one that pays five days early: that case stays in the radar.
PAID_EARLY_DAYS = 3
# ... and at least this share of the usual (median) amount: a part payment leaves the rest due.
PAID_MIN_SHARE = 0.9
# How far back the deadline before this one can lie (provisional tax is quarterly).
_PREVIOUS_DEADLINE_WITHIN_DAYS = 130
# A payment that says one of these is not the period's own return: an instalment of a
# restructured or deferred debt (6183, tecil), a late-payment charge, the second return a
# withholding agent files (KDV2, "2 no'lu", tevkifat, sorumlu sıfatıyla), deferred import VAT
# (ertelenen), a personal premium (Bağ-Kur). Matched on folded text (no case, no accents).
_NOT_THE_PERIODS_OWN = (
    "taksit", "yapilandirma", "gecikme", "faiz", "ceza",
    "kdv2", "kdv 2", "kdv-2", "2 no", "tevkifat", "sorumlu", "tecil", "ertelen", "6183",
    "bagkur", "bag kur", "bag-kur",
)


@dataclass(frozen=True)
class _TaxPayment:
    amount_cents: int
    day: date
    text: str   # folded counterparty + description


def _periods_own(p: _TaxPayment, kind: str) -> bool:
    """A payment of the period's own return of `kind`, whatever its size."""
    if any(w in p.text for w in _NOT_THE_PERIODS_OWN):
        return False
    # "prim hizmet" classifies the withholding-and-premium return as SGK; it is not the SGK premium.
    return not (kind == "sgk" and ("muhtasar" in p.text or "stopaj" in p.text))


def _settles_a_deadline(p: _TaxPayment, kind: str, median: int) -> bool:
    """Can this payment be the ordinary, whole payment of one deadline of `kind`?"""
    return p.amount_cents >= PAID_MIN_SHARE * median and _periods_own(p, kind)


def _paid_in_window(ordinary: list[_TaxPayment], due: date, latest: date) -> bool:
    return any(due - timedelta(days=PAID_EARLY_DAYS) <= p.day <= min(latest, due) for p in ordinary)


def _already_paid(payments: list[_TaxPayment], kind: str, median: int, due: date, anchor: date) -> bool:
    """True only when the deadline `due` has plainly been paid.

    All of:
    - this tax has never been paid twice in one calendar month (two workplaces each pay their
      own SGK: one payment does not settle the deadline). Counted over every payment of the
      period's own return, large or small: a head office paying 18.000 and a branch 10.000
      are two payments, though the smaller is under the "usual size" bar;
    - an ordinary payment (`_settles_a_deadline`) up to `anchor`, in the `PAID_EARLY_DAYS`
      before the due date;
    - the deadline before this one was paid the same way, in its own window: so the payment
      near this deadline is not the previous period's, paid late.
    Anything else: the deadline is projected.
    """
    months = [(p.day.year, p.day.month) for p in payments if _periods_own(p, kind)]
    if len(months) != len(set(months)):
        return False
    ordinary = [p for p in payments if _settles_a_deadline(p, kind, median)]
    if not _paid_in_window(ordinary, due, anchor):
        return False
    earlier = [
        d.due
        for d in statutory_deadlines(due - timedelta(days=_PREVIOUS_DEADLINE_WITHIN_DAYS), due - timedelta(days=1))
        if d.kind == kind
    ]
    return bool(earlier) and _paid_in_window(ordinary, earlier[-1], earlier[-1])


def _last_day_of_month(year: int, month: int) -> int:
    next_m = month + 1 if month < 12 else 1
    next_y = year if month < 12 else year + 1
    return (date(next_y, next_m, 1) - timedelta(days=1)).day


async def get_historical_tax_averages(db: AsyncSession, org_id: str, currency: str = "TRY") -> dict[str, int]:
    """Median of past cash payments to the tax office / SGK, per kind of tax (in `currency` only)."""
    return {kind: median for kind, (median, _) in (await get_historical_tax_stats(db, org_id, currency)).items()}


async def _tax_payments(db: AsyncSession, org_id: str, currency: str) -> dict[str, list[_TaxPayment]]:
    """Past cash payments to the tax office / SGK per kind of tax, in `currency` only."""
    rows = (
        (
            await db.execute(
                select(CanonicalTransaction).where(
                    CanonicalTransaction.org_id == org_id,
                    CanonicalTransaction.basis == "cash",
                    CanonicalTransaction.ledger_status == "active",
                    CanonicalTransaction.direction == "expense",
                    CanonicalTransaction.amount_cents > 0,
                    money_rows(),
                    CanonicalTransaction.currency == currency,
                )
            )
        )
        .scalars()
        .all()
    )

    buckets: dict[str, list[_TaxPayment]] = {"kdv": [], "sgk": [], "muhtasar": [], "gecici_vergi": []}
    for r in rows:
        kind = _classify(r.counterparty, r.description)
        if kind:
            when = r.transaction_date
            day = (when.astimezone(UTC) if when.tzinfo else when).date()
            buckets[kind].append(_TaxPayment(r.amount_cents, day, fold(f"{r.counterparty or ''} {r.description or ''}")))
    return buckets


def _medians(payments: dict[str, list[_TaxPayment]]) -> dict[str, tuple[int, int]]:
    medians: dict[str, tuple[int, int]] = {}
    for kind, paid in payments.items():
        if paid:
            s = sorted(p.amount_cents for p in paid)
            medians[kind] = (s[len(s) // 2], len(s))
    return medians


async def get_historical_tax_stats(
    db: AsyncSession, org_id: str, currency: str = "TRY"
) -> dict[str, tuple[int, int]]:
    """Per kind of tax: (median of past cash payments, how many payments it is taken over).

    Only payments in `currency`: a median over lira and dollars is a number in neither."""
    return _medians(await _tax_payments(db, org_id, currency))


@dataclass(frozen=True)
class StatutoryDeadline:
    """One statutory deadline: what it is and the day it falls on (holiday-shifted)."""

    kind: str
    label: str
    due: date
    account_code: str
    key: str
    rule: TaxRule
    # The rule is verified AND the weekend/holiday shift behind `due` is verified.
    verified: bool = False


VERIFIED_LABEL = "doğrulandı"
UNVERIFIED_LABEL = "doğrulanmadı — mali müşavirinize teyit ettirin"

_ACCOUNT = {"kdv": "391", "sgk": "361", "muhtasar": "360", "gecici_vergi": "193"}
_TITLE = {
    "kdv": "KDV Ödemesi",
    "sgk": "SGK Prim Ödemesi",
    "muhtasar": "Muhtasar / Stopaj Ödemesi",
    "gecici_vergi": "Geçici Vergi",
}


def _due_date(rule: TaxRule, year: int, month: int) -> date:
    last = _last_day_of_month(year, month)
    return date(year, month, last if rule.due_day == LAST_DAY else min(rule.due_day or last, last))


def statutory_deadlines(anchor: date, horizon_end: date) -> list[StatutoryDeadline]:
    """The statutory deadlines between `anchor` and `horizon_end`, nearest first.

    Pure: no company, no amounts. The day rules are the records in `tax_rules`; each
    deadline carries its rule and whether that rule and its shift are verified. Shared by
    the Cash Radar (which keeps only the taxes a company has paid) and the accountant's
    calendar (which shows them for every client).
    """
    found: dict[str, StatutoryDeadline] = {}

    def add(rule: TaxRule, label: str, raw: date, account: str, key: str) -> None:
        due, shift_ok = next_working_day(raw)
        if anchor <= due <= horizon_end:
            found.setdefault(
                key, StatutoryDeadline(rule.tax_type or "", label, due, account, key, rule, rule.verified and shift_ok)
            )

    kdv, sgk, muh = RULE_FOR_TAX_TYPE["kdv"], RULE_FOR_TAX_TYPE["sgk"], RULE_FOR_TAX_TYPE["muhtasar"]
    # Monthly obligations: the month of the deadline, a month back and a few ahead.
    months_ahead = (horizon_end.year - anchor.year) * 12 + (horizon_end.month - anchor.month) + 2
    for m_offset in range(-1, max(5, months_ahead)):
        year = anchor.year + (anchor.month - 1 + m_offset) // 12
        month = (anchor.month - 1 + m_offset) % 12 + 1
        tag = f"{month:02d}/{year}"
        add(kdv, f"{_TITLE['kdv']} ({tag})", _due_date(kdv, year, month), _ACCOUNT["kdv"], f"kdv{tag}")
        add(sgk, f"{_TITLE['sgk']} ({tag})", _due_date(sgk, year, month), _ACCOUNT["sgk"], f"sgk{tag}")
        add(muh, f"{_TITLE['muhtasar']} ({tag})", _due_date(muh, year, month), _ACCOUNT["muhtasar"], f"muh{tag}")

    # Provisional tax: quarter q ends in month 3q; due on the 17th, two months later.
    # The fourth quarter exists from 2025 (Law 7566); the previous year's Q4 falls in February.
    gec = RULE_FOR_TAX_TYPE["gecici_vergi"]
    for quarter_year in range(anchor.year - 1, horizon_end.year + 1):
        for quarter in (1, 2, 3, 4):
            if quarter == 4 and quarter_year < 2025:
                continue
            due_month = 3 * quarter + gec.month_lag
            raw = date(quarter_year + (1 if due_month > 12 else 0), (due_month - 1) % 12 + 1, gec.due_day or 17)
            add(gec, f"{_TITLE['gecici_vergi']} Q{quarter} ({quarter_year})", raw, _ACCOUNT["gecici_vergi"], f"gec{quarter}{quarter_year}")

    return sorted(found.values(), key=lambda d: (d.due, d.kind))


def period_deadline(tax_type: str, year: int, month: int) -> StatutoryDeadline | None:
    """The deadline of the tax for the period (`year`, `month`): the one date any consumer states for it.

    A monthly tax falls due the month after the period; provisional tax (`gecici_vergi`) is for the quarter
    that `month` belongs to and exists for the fourth quarter only from 2025. None when the rule has no
    generated date or the period has no such return. The date is holiday-shifted; `verified` is the rule AND the shift.
    """
    rule = RULE_FOR_TAX_TYPE.get(tax_type)
    if rule is None or rule.due_day is None:
        return None
    if tax_type == "gecici_vergi":
        quarter = (month - 1) // 3 + 1
        if quarter == 4 and year < 2025:
            return None
        due_month = 3 * quarter + rule.month_lag
        raw = date(year + (1 if due_month > 12 else 0), (due_month - 1) % 12 + 1, rule.due_day)
        label = f"{_TITLE[tax_type]} Q{quarter} ({year})"
        key = f"gec{quarter}{year}"
    else:
        ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
        raw = _due_date(rule, ny, nm)
        tag = f"{month:02d}/{year}"
        label = f"{_TITLE[tax_type]} (dönem {tag})"
        key = f"{tax_type}{tag}"
    due, shift_ok = next_working_day(raw)
    return StatutoryDeadline(tax_type, label, due, _ACCOUNT[tax_type], key, rule, rule.verified and shift_ok)


def deadline_record(d: StatutoryDeadline) -> dict[str, object]:
    """A deadline as a consumer shows it: the date with its rule's source and whether it is verified."""
    return {
        "due_date": d.due.isoformat(),
        "label": d.label,
        "tax_type": d.kind,
        "rule_key": d.rule.key,
        "verified": d.verified,
        "verification_label": VERIFIED_LABEL if d.verified else UNVERIFIED_LABEL,
        "source_label": d.rule.source_label,
        "source_url": d.rule.source_url,
        "checked_on": d.rule.checked_on.isoformat(),
    }


async def project_tax_obligations(
    db: AsyncSession,
    org_id: str,
    anchor: date,
    horizon_weeks: int = 13,
    currency: str = "TRY",
) -> list[TaxObligationProjection]:
    """Statutory deadlines inside the horizon, with amounts from past payments.

    A deadline plainly paid already (see `_already_paid`) is left out: its money has left the account."""
    horizon_end = anchor + timedelta(days=7 * horizon_weeks - 1)
    payments = await _tax_payments(db, org_id, currency)
    historical = _medians(payments)
    return [
        TaxObligationProjection(
            id=f"tax_{d.kind}_{d.due.isoformat()}",
            tax_type=d.kind,
            title=d.label,
            amount_cents=historical[d.kind][0],
            expected_date=d.due,
            source_basis="historical_cash_median",
            account_code=d.account_code,
            due_rules_verified=d.verified,
            observed_payments=historical[d.kind][1],
            rule_key=d.rule.key,
            rule_source_url=d.rule.source_url,
            rule_source_label=d.rule.source_label,
            rule_checked_on=d.rule.checked_on.isoformat(),
        )
        for d in statutory_deadlines(anchor, horizon_end)
        if d.kind in historical
        and not _already_paid(payments[d.kind], d.kind, historical[d.kind][0], d.due, anchor)
    ]
