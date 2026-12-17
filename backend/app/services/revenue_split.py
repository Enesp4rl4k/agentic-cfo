"""What a revenue (or expense) figure is made of, and where it may count one sale twice.

The profit view is "book rows, or documents plus cash that pays no document" (`ledger.company_rows`). So a revenue
figure is money of four kinds, and the owner can read it only if it says which:

  * received  : bank movements, and invoices already paid (a bank line settled them)   - "bankaya girdi"
  * open      : invoices still unpaid, at the amount that is still owed                - "henüz tahsil edilmedi"
  * book      : rows of the books (e-Defter), which say neither                         - "defter kaydı"
  * unknown   : invoices the ledger does not follow (no readable counterparty, a return) - "ödenip ödenmediği bilinmiyor"

The parts add up to the figure exactly, per currency and per direction (income and expense are separate).

An invoice and a receipt of the same customer are NOT a double count in themselves: an open-items list states what
is STILL unpaid ("Kalan Tutar"), so receipts in the records paid other invoices. A real risk exists only when an
open invoice may already have been paid by a bank line nobody has tied to it:

  * `proposal`: a settlement proposal nobody answered. Its bank line is already left out of profit (it "pays an
    invoice, or may": `reconciliation.rows_settling_items`), so no total moves; what moves is the split: that much of
    "still unpaid" may already be paid. Said, with where to answer.
  * `invoice_before_receipt`: the open item comes from an invoice DOCUMENT (an e-Fatura XML, a PDF), whose amount is
    the whole invoice, and the same party has an untied bank line in the same direction and currency dated on or
    after the invoice date. Both are in the figure: at most min(still unpaid, those bank lines) is counted twice.

An open item that comes from a list stating what remains is never in the second case. Where the stored data cannot
say what an item came from (no recorded kind, a table file), only the first case applies.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise
from app.core.invoice_identity import open_item_key
from app.core.tdhp import BILANCO_KATEGORILERI
from app.models.analysis_job import AnalysisJob
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services.ingest import schemas as S
from app.services.ledger_documents import BOOK, CASH, DOCUMENT, day_of
from app.services.reconciliation import PROPOSED, _name_in

SOURCE_KIND = "source_kind"  # AnalysisJob.result_metadata: what the upload was recognised as (`ingest.schemas`)
_DOCUMENT_EXTENSIONS = (".xml", ".pdf")  # a file of these is an invoice itself, whatever else is unknown about it


def _is_invoice_document(job: AnalysisJob | None) -> bool:
    """True when the job's file is an invoice document (whole amounts), False for a list or when it cannot be told."""
    if job is None:
        return False
    kind = (job.result_metadata or {}).get(SOURCE_KIND)
    if kind:
        return kind not in (S.ACIK_KALEM, S.BANKA_EKSTRESI, S.MIZAN, "karma")
    return str(job.filename or "").lower().endswith(_DOCUMENT_EXTENSIONS)


def _empty() -> dict[str, int]:
    return {"total_cents": 0, "cash_cents": 0, "open_cents": 0, "book_cents": 0, "unknown_cents": 0}


async def profit_parts(db: AsyncSession, org_id: str, profit_rows: list[Any]) -> dict[str, dict[str, Any]]:
    """Per currency: {"income": parts, "expense": parts, "double_count": [...], "at_most": {"income", "expense"}}.

    `parts` = {total_cents, cash_cents, open_cents, book_cents, unknown_cents} with total = the sum of the others. Each entry of
    `double_count` = {direction, counterparty, reason, open_cents, bank_cents, at_most_cents}; `at_most` sums them per
    direction (the most the figure may count twice: 0 when nothing is at risk)."""
    earned = [r for r in profit_rows if r.corrects_id is None and r.category not in BILANCO_KATEGORILERI]
    if not earned:
        return {}
    items = {
        i.document_id: i
        for i in (await db.execute(select(OpenItem).where(OpenItem.org_id == org_id))).scalars()
    }
    out: dict[str, dict[str, Any]] = {}
    unpaid_of_item: dict[str, int] = {}
    for r in earned:
        cur = normalise(r.currency) or ""
        side = out.setdefault(cur, {"currency": cur, "income": _empty(), "expense": _empty(), "double_count": []})
        parts = side["income" if r.direction == "income" else "expense"]
        parts["total_cents"] += r.amount_cents
        if r.basis == BOOK:
            parts["book_cents"] += r.amount_cents
        elif r.basis == DOCUMENT:
            item = items.get(open_item_key(r.source_record_id))
            if item is None:  # nothing follows this invoice: no bank line says it was paid, and none says it was not
                parts["unknown_cents"] += r.amount_cents
                continue
            unpaid = min(max(item.amount_cents - item.paid_cents, 0), r.amount_cents) if item.status == "open" else 0
            if unpaid:
                unpaid_of_item[item.id] = unpaid
            parts["open_cents"] += unpaid
            parts["cash_cents"] += r.amount_cents - unpaid
        else:
            parts["cash_cents"] += r.amount_cents
    if unpaid_of_item:
        await _double_counts(db, org_id, items, unpaid_of_item, earned, out)
    for side in out.values():
        # `at_most`: what the figure may count twice (an invoice and its own receipt). `may_be_paid`: what of "still
        # unpaid" a bank line proposed to settle may already have paid (no total moves: that line is left out).
        for name, twice in (("at_most", True), ("may_be_paid", False)):
            side[name] = {
                d: sum(x["at_most_cents"] for x in side["double_count"] if x["direction"] == d and x["counted_twice"] is twice)
                for d in ("income", "expense")
            }
    return out


async def _double_counts(
    db: AsyncSession, org_id: str, items: dict[str, OpenItem], unpaid: dict[str, int], earned: list[Any], out: dict[str, dict[str, Any]],
) -> None:
    by_id = {i.id: i for i in items.values() if i.id in unpaid}
    proposed: dict[str, int] = defaultdict(int)
    for m in (await db.execute(select(OpenItemMatch).where(
        OpenItemMatch.org_id == org_id, OpenItemMatch.status == PROPOSED,
        OpenItemMatch.open_item_id.in_(list(by_id)),
    ))).scalars():
        proposed[m.open_item_id] += int(m.amount_cents)
    jobs = {
        j.id: j for j in (await db.execute(
            select(AnalysisJob).where(AnalysisJob.id.in_({i.source_job_id for i in by_id.values() if i.source_job_id}))
        )).scalars()
    } if any(i.source_job_id for i in by_id.values()) else {}
    cash = [r for r in earned if r.basis == CASH]
    open_sum: dict[tuple[str, str, str], int] = defaultdict(int)
    bank_ids: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    bank_sum: dict[tuple[str, str, str], int] = defaultdict(int)
    proposal_sum: dict[tuple[str, str, str], int] = defaultdict(int)
    for item in by_id.values():
        direction = "income" if item.direction == "receivable" else "expense"
        cur = normalise(item.currency) or ""
        key = (cur, direction, item.counterparty or "")
        if item.id in proposed:
            proposal_sum[key] += min(unpaid[item.id], proposed[item.id])
        if not _is_invoice_document(jobs.get(item.source_job_id or "")) or not item.counterparty:
            continue
        paying = [
            c for c in cash
            if c.direction == direction and c.currency == item.currency and day_of(c.transaction_date) >= item.issue_date
            and _name_in(item.counterparty, c.description)
        ]
        if not paying:
            continue
        open_sum[key] += unpaid[item.id]
        for c in paying:
            if c.id not in bank_ids[key]:
                bank_ids[key].add(c.id)
                bank_sum[key] += c.amount_cents
    for (cur, direction, name), amount in sorted(proposal_sum.items()):
        if amount > 0:
            out[cur]["double_count"].append({
                "direction": direction, "counterparty": name, "reason": "proposal",
                "open_cents": amount, "bank_cents": amount, "at_most_cents": amount, "counted_twice": False,
            })
    for (cur, direction, name), amount in sorted(open_sum.items()):
        out[cur]["double_count"].append({
            "direction": direction, "counterparty": name, "reason": "invoice_before_receipt",
            "open_cents": amount, "bank_cents": bank_sum[(cur, direction, name)],
            "at_most_cents": min(amount, bank_sum[(cur, direction, name)]), "counted_twice": True,
        })
