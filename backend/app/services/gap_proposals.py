"""What the product may say about a payment or a collection that sits in a cash gap.

One table decides it, for the radar screen, the printed weekly summary and the Monday e-mail alike
(all three read `Shortfall.actions`, which `services.cash_radar` builds from here). What a person could do
about an outflow depends on what the outflow IS: a supplier's invoice can be talked over, a salary,
a tax or a cheque cannot, and nothing in our data says who a rent or an unnamed recurring payment goes to.
So a sentence is attached only to the kinds listed beside it, and the kind is read from what the
documents say (the open item's instrument, the tax calendar, the words of the label); when none fits
the item is named with its amount and nothing is said about whom to talk to.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol, TypeVar

from app.core.turkish import fold

R = TypeVar("R", bound="Row")

# Outflow kinds.
SUPPLIER_INVOICE = "supplier_invoice"
PAYROLL = "payroll"
TAX = "tax"
RENT = "rent"
LOAN = "loan"
CHEQUE_NOTE = "cheque_note"
RECURRING = "recurring"  # repeats in the history, but the words say nothing more
UNKNOWN = "unknown"
# Inflow kinds.
CUSTOMER_INVOICE = "customer_invoice"

PAYABLE_KINDS = (SUPPLIER_INVOICE, PAYROLL, TAX, RENT, LOAN, CHEQUE_NOTE, RECURRING, UNKNOWN)
RECEIVABLE_KINDS = (CUSTOMER_INVOICE, CHEQUE_NOTE, UNKNOWN)

DEFER = "defer_payment"
NOTE = "gap_item"  # a fact about the item, no advice about whom to talk to
EARLY = "early_collection"
FINANCING = "financing"


class Row(Protocol):
    """What of a radar item the sentences read (`cash_radar.RadarItem`)."""

    @property
    def instrument(self) -> str: ...
    @property
    def counterparty(self) -> str | None: ...
    @property
    def description(self) -> str | None: ...
    @property
    def expected_date(self) -> str: ...


@dataclass(frozen=True)
class Proposal:
    """One sentence pair the product may show, and the only kinds it may be shown for."""

    action_type: str
    title: str  # the item's name is appended after a colon when `named`
    detail: str  # {week} {amount} {date}
    named: bool
    kinds: tuple[str, ...]


_BIGGEST = "{week}. haftadaki {amount} ödemesi o haftanın en büyük çıkışı"

# kind -> the proposal for an outflow of that kind. The single source; `tests/test_gap_proposals.py` guards it.
PAYMENT_PROPOSALS: dict[str, Proposal] = {
    SUPPLIER_INVOICE: Proposal(
        DEFER, "Vadesi uzatılabilecek ödeme", _BIGGEST + "; vade uzatımı için tedarikçiyle görüşülebilir.", True, (SUPPLIER_INVOICE,)
    ),
    PAYROLL: Proposal(
        NOTE, "Personel ödemesi", _BIGGEST + "; bu bir personel ödemesi.", False, (PAYROLL,)
    ),
    TAX: Proposal(NOTE, "Vergi veya SGK ödemesi", _BIGGEST + ".", True, (TAX,)),
    RENT: Proposal(NOTE, "Kira ödemesi", _BIGGEST + ".", False, (RENT,)),
    LOAN: Proposal(NOTE, "Kredi taksiti", _BIGGEST + "; bankayla görüşülebilir.", False, (LOAN,)),
    CHEQUE_NOTE: Proposal(
        NOTE, "Çek veya senet vadesi", "{week}. haftada {date} vadeli {amount} tutarında bir çek veya senet var; o haftanın en büyük çıkışı.",
        True, (CHEQUE_NOTE,),
    ),
    RECURRING: Proposal(
        NOTE, "Düzenli ödeme", _BIGGEST + "; geçmiş ödemelerden tekrar eden bir ödeme olarak hesaplandı.", True, (RECURRING,)
    ),
    UNKNOWN: Proposal(NOTE, "Bu haftanın en büyük çıkışı", "{week}. haftadaki {amount} ödemesi.", True, (UNKNOWN,)),
}

# kind -> the proposal for an inflow of that kind. A cheque or note is paid on its own day: no "öne çek".
COLLECTION_PROPOSALS: dict[str, Proposal] = {
    CUSTOMER_INVOICE: Proposal(
        EARLY,
        "Öne çekilebilecek tahsilat",
        "{amount} tutarındaki alacak {date} tarihinde bekleniyor; {week}. haftadan önce tahsil edilirse açık küçülür.",
        True,
        (CUSTOMER_INVOICE,),
    ),
}

# The words of a label that say what a payment is. A word that fits several kinds is not listed.
_WORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (PAYROLL, re.compile(r"\b(maas|personel|bordro)")),
    (TAX, re.compile(r"\b(sgk|vergi|kdv|muhtasar|stopaj)")),
    (LOAN, re.compile(r"\b(kredi|leasing)")),
    (RENT, re.compile(r"\bkira")),
)


def _by_words(*texts: str | None) -> str | None:
    folded = " ".join(fold(t) for t in texts if t)
    return next((kind for kind, rx in _WORDS if rx.search(folded)), None)


def payable_kind(instrument: str, counterparty: str | None, description: str | None) -> str:
    """The kind of an outflow, from the document first and the label's words second; UNKNOWN when neither says."""
    if instrument == "tax":
        return TAX
    if instrument in ("cheque", "promissory_note"):
        return CHEQUE_NOTE
    by_words = _by_words(counterparty, description)
    if by_words:
        return by_words
    if instrument == "recurring":
        return RECURRING
    return SUPPLIER_INVOICE if instrument == "invoice" else UNKNOWN


def repeats_by_nature(description: str | None) -> bool:
    """A salary, a tax, a rent or a loan instalment comes back every period: it is never said to be "tek seferlik"."""
    return _by_words(description) is not None


def institution(counterparty: str | None, description: str | None) -> str:
    """"SGK ödemesi" for social security, "GİB ödemesi" for the tax office's lines, the neutral wording when the label says neither."""
    folded = fold(f"{description or ''}")
    if re.search(r"\bsgk", folded):
        return "SGK ödemesi"
    if re.search(r"\b(vergi|kdv|muhtasar|stopaj|gecici)", folded):
        return "GİB ödemesi"
    return PAYMENT_PROPOSALS[TAX].title


def receivable_kind(instrument: str) -> str:
    if instrument in ("cheque", "promissory_note"):
        return CHEQUE_NOTE
    return CUSTOMER_INVOICE if instrument == "invoice" else UNKNOWN


def item_name(instrument: str, counterparty: str | None, description: str | None) -> str | None:
    """What the item is called on screen: a tax line by its description, the rest by who it is with."""
    return (description if instrument == "tax" else counterparty or description) or None


def _render(p: Proposal, name: str | None, **fields: str) -> tuple[str, str]:
    title = f"{p.title}: {name}" if p.named and name else p.title
    return title, p.detail.format(**fields)


def payment_action(row: Row, week: int, amount: str, date_text: str) -> dict[str, str]:
    """`type`, `title`, `detail` for the largest outflow of the gap week. `row` is a RadarItem."""
    kind = payable_kind(row.instrument, row.counterparty, row.description)
    proposal = PAYMENT_PROPOSALS[kind]
    title, detail = _render(
        proposal, item_name(row.instrument, row.counterparty, row.description),
        week=str(week), amount=amount, date=date_text,
    )
    if kind == TAX:  # each tax line names its own office, never the shared "GİB / SGK" label
        title = title.replace(proposal.title, institution(row.counterparty, row.description), 1)
    return {"type": proposal.action_type, "title": title, "detail": detail}


def collection_candidates(rows: list[R]) -> list[R]:
    """The inflows a person could ask to be paid sooner: invoices, not a cheque or note on its own day."""
    return [r for r in rows if receivable_kind(r.instrument) in COLLECTION_PROPOSALS]


def collection_action(row: Row, week: int, amount: str) -> dict[str, str]:
    proposal = COLLECTION_PROPOSALS[receivable_kind(row.instrument)]
    title, detail = _render(proposal, row.counterparty or None, week=str(week), amount=amount, date=row.expected_date)
    return {"type": proposal.action_type, "title": title, "detail": detail}


def driver_sentence(row: Row | None, week: int, amount: str, known_only: bool = False) -> str:
    """Why the gap week is named: the week's largest outflow, said as a fact. Never a guessed counterparty type."""
    if row is None:
        # No outflow in the week and still below zero: the balance was already below zero before it (never "outflows exceed").
        return f"{week}. haftada yeni çıkış yok; bakiye bu haftadan önce de eksiydi."
    name = item_name(row.instrument, row.counterparty, row.description)
    what = f"{name} ({amount})" if name else amount
    if known_only:  # no receivable is recorded: the balance is negative only after the known payments, not a forecast
        return f"{week}. haftada, yalnızca bilinen ödemeler düşüldüğünde bakiye eksi görünüyor; o haftanın en büyük çıkışı: {what}."
    return f"{week}. haftada bakiye eksiye düşüyor; o haftanın en büyük çıkışı: {what}."


def financing_action(first_week: int, lowest_week: int, lowest: str, deepest_cents: int) -> dict[str, object]:
    """The deepest negative balance of the 13 weeks, said as that: not the first week's gap, not a loan size."""
    return {
        "type": FINANCING,
        "title": f"En düşük bakiye: eksi {lowest}",
        "detail": (
            f"Açık {first_week}. haftada başlıyor; bakiye {lowest_week}. haftanın sonunda en düşük seviyesine "
            f"(eksi {lowest}) iniyor. Bu tutar, 13 haftalık radardaki en derin eksi bakiyedir; "
            "kapatılması için tahsilat, ödeme düzeni ya da finansman gibi bir kaynak gerekir."
        ),
        "amount_cents": deepest_cents,
    }
