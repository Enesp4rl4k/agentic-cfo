"""Where the company's profit view may count one sale twice.

The profit view is "documents, plus cash that pays no document" (`ledger.company_rows`): an invoice and the
bank line that pays it are one sale, and reconciliation ties them together (`reconciliation`), after which only
the invoice counts. A bank line that no invoice has been tied to stays in as a sale of its own.

That is right while the documents are the whole of the sales. A list of open invoices is not: it holds only
what is still unpaid. A customer can then have an open invoice AND a bank receipt in the same period, and
nothing in the records says whether the receipt paid that invoice (counted twice: once as the invoice, once as
the money) or an older one that is not in the records (counted once). Same on the cost side with a supplier.

This module finds those pairs, by the counterparty's name as the reconciliation reads it. It does not guess
which case it is: a profit figure that contains such a pair cannot be told apart from a double count, so the
figures that read it say "not computed" and why (`pnl_agent`, `ledger_summary`), and the pair is the thing a
person resolves (the matching the reconciliation proposes). Cash flow is not affected: it reads cash only.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise
from app.core.invoice_identity import open_item_key
from app.core.tdhp import BILANCO_KATEGORILERI
from app.models.open_item import OpenItem
from app.services.ledger_documents import CASH, DOCUMENT
from app.services.reconciliation import _name_in


async def profit_overlaps(db: AsyncSession, org_id: str, profit_rows: list[Any]) -> list[dict[str, Any]]:
    """Counterparties that have an invoice still open AND an unmatched bank line, in one direction and currency,
    among `profit_rows`. One entry each: {direction, currency, counterparty, open_cents, cash_cents, open_rows,
    cash_rows}; empty when no figure reads a pair."""
    earned = [r for r in profit_rows if r.corrects_id is None and r.category not in BILANCO_KATEGORILERI]
    documents = [r for r in earned if r.basis == DOCUMENT]
    cash = [r for r in earned if r.basis == CASH]
    if not documents or not cash:
        return []
    items = {
        i.document_id: i
        for i in (await db.execute(
            select(OpenItem).where(OpenItem.org_id == org_id, OpenItem.status == "open")
        )).scalars()
        if i.amount_cents > i.paid_cents
    }
    open_cents: dict[tuple[str, str, str], int] = defaultdict(int)
    open_rows: dict[tuple[str, str, str], int] = defaultdict(int)
    cash_ids: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for doc in documents:
        item = items.get(open_item_key(doc.source_record_id))
        if item is None or not item.counterparty:
            continue
        currency = normalise(doc.currency) or ""
        paid_by = [
            c for c in cash
            if c.direction == doc.direction and (normalise(c.currency) or "") == currency
            and _name_in(item.counterparty, c.description)
        ]
        if not paid_by:
            continue
        key = (doc.direction, currency, item.counterparty)
        open_cents[key] += item.amount_cents - item.paid_cents
        open_rows[key] += 1
        cash_ids[key] |= {c.id for c in paid_by}
    amount = {c.id: c.amount_cents for c in cash}
    return [
        {
            "direction": direction, "currency": currency, "counterparty": counterparty,
            "open_cents": open_cents[key], "open_rows": open_rows[key],
            "cash_cents": sum(amount[i] for i in cash_ids[key]), "cash_rows": len(cash_ids[key]),
        }
        for key in sorted(open_cents)
        for direction, currency, counterparty in [key]
    ]


def not_computed_reason(overlaps: list[dict[str, Any]]) -> str:
    """The sentence that stands where the profit figures would be (Turkish, plain: it is shown as it is)."""
    names = ", ".join(sorted({o["counterparty"] for o in overlaps})[:3])
    more = "" if len({o["counterparty"] for o in overlaps}) <= 3 else " ve diğerleri"
    return (
        "Gelir ve gider rakamları hesaplanmadı: aynı kişiler için hem açık fatura hem banka hareketi var "
        f"({names}{more}). Banka hareketinin o faturayı kapatıp kapatmadığı bilinmiyor; "
        "kapattıysa aynı satış iki kez sayılırdı. Eksik olan bilgi: hangi banka hareketinin hangi faturaya ait olduğu."
    )


def mask_overlaps(summaries: list[dict[str, Any]], overlaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per-currency totals with the revenue and expense of a currency that has an overlap taken out (None, not 0)."""
    stuck = {o["currency"] for o in overlaps}
    return [
        {**s, "revenue_cents": None, "expense_cents": None, "profit_overlap": True} if s.get("currency") in stuck else s
        for s in summaries
    ]
