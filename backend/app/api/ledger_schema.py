"""The company-ledger summary, typed: its figures and the period they were read for."""
from __future__ import annotations

from pydantic import BaseModel


class LedgerPeriodOut(BaseModel):
    start: str | None
    end: str | None
    months: int
    label: str | None
    is_default: bool
    available_start: str | None
    available_end: str | None
    available_months: int
    future_rows: int
    future_latest: str | None


class LastUploadOut(BaseModel):
    filename: str | None = None
    new: int = 0
    already: int = 0
    possible_duplicate: int = 0
    no_date: int = 0
    settled: int = 0
    proposed: int = 0
    # Invoices with a free-form number and no counterparty: they cannot be told from
    # another supplier's same number (plan v10 G23).
    no_counterparty: int = 0
    # Invoices that joined the nearest of too many versions of one number ("çok sayıda sürüm").
    many_versions: int = 0


class OpenItemsOut(BaseModel):
    receivable_cents: int
    payable_cents: int
    no_due_date: int
    other_currency: int


class LedgerMonthOut(BaseModel):
    month: str
    cash_in_cents: int
    cash_out_cents: int


class FigurePartsOut(BaseModel):
    """What one revenue (or expense) figure is made of: the parts add up to `total_cents`."""

    total_cents: int
    cash_cents: int   # received (paid) through the bank, invoices already settled included
    open_cents: int   # invoices still unpaid, at what is still owed
    book_cents: int   # rows of the books, which say neither
    unknown_cents: int = 0  # invoices the ledger does not follow: paid or not is not known


class DoubleCountOut(BaseModel):
    """An open invoice that a bank line nobody has tied to it may already have paid (`revenue_split`)."""

    direction: str
    counterparty: str
    reason: str  # proposal | invoice_before_receipt
    open_cents: int
    bank_cents: int
    at_most_cents: int
    counted_twice: bool  # False: a proposal, whose bank line is already left out of the profit figures


class CurrencyPartsOut(BaseModel):
    income: FigurePartsOut
    expense: FigurePartsOut
    double_count: list[DoubleCountOut]
    at_most: dict[str, int]      # per direction: the most the figure may count twice
    may_be_paid: dict[str, int]  # per direction: of "still unpaid", what a proposed bank line may already have paid


class CurrencySubtotalOut(BaseModel):
    """One non-base currency, summed on its own. Never added to the base figures."""

    currency: str
    revenue_cents: int
    expense_cents: int
    cash_in_cents: int
    cash_out_cents: int
    rows: int
    # Rows whose currency was assumed at upload rather than read (0 until the flag exists).
    assumed_rows: int = 0


class LedgerSummaryOut(BaseModel):
    # "guncelleniyor" while an upload's ledger write is running, "takildi" when it is owed but stuck, else None.
    ledger_update: str | None = None
    last_upload: LastUploadOut | None
    open_items: OpenItemsOut
    rows: int
    # The headline currency (`core/currency_totals.effective_base`): the confirmed base currency, or the
    # one currency the data holds while unconfirmed. None when several currencies are present and none
    # is confirmed: then there is no single headline, the headline figures are 0, and `currency_totals`
    # shows every currency side by side.
    currency: str | None
    # confirmed | single_unconfirmed | ambiguous | no_data
    base_state: str
    base_confirmed: bool
    # Where an owner or admin confirms the company currency.
    confirm_path: str
    revenue_cents: int
    expense_cents: int
    # What each currency's revenue and expense are made of, and where a sale may count twice (`revenue_split`).
    parts: dict[str, CurrencyPartsOut] = {}
    # Every currency other than the headline, reported separately and not converted (no rate source).
    other_currencies: list[CurrencySubtotalOut]
    # Every currency, headline included, one entry each.
    currency_totals: list[CurrencySubtotalOut]
    possible_duplicates: int
    period: LedgerPeriodOut
    months: list[LedgerMonthOut]
