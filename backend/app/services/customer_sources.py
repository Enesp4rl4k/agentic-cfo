"""Where each receivable on a customer card came from, and which bank line closed it (Müşteri kartı).

Read-only lookups for the records the card lists, fixed in number whatever the size of the customer: the uploaded file
an item came from (its name and the day it was uploaded), and for a closed item the bank statement line behind its last
confirmed match. The number of the row INSIDE the file is not stored anywhere, so it is never shown or guessed; the
card says so.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob
from app.models.canonical_transaction import CanonicalTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch

_CHUNK = 400
T = TypeVar("T")


def chunks(values: Sequence[T], size: int = _CHUNK) -> Iterator[Sequence[T]]:
    for start in range(0, len(values), size):
        yield values[start:start + size]


@dataclass(frozen=True)
class Paid:
    """The last confirmed bank match of a closed item: the day the money moved and the line it came from."""

    on: date
    ledger_row_id: str


async def confirmed_matches(db: AsyncSession, org_id: str, item_ids: Sequence[str]) -> dict[str, list[OpenItemMatch]]:
    """Confirmed matches per item. Proposed and rejected ones are never read."""
    out: dict[str, list[OpenItemMatch]] = {}
    for part in chunks(list(item_ids)):
        rows = await db.execute(
            select(OpenItemMatch).where(
                OpenItemMatch.org_id == org_id, OpenItemMatch.status == "confirmed", OpenItemMatch.open_item_id.in_(part),
            )
        )
        for match in rows.scalars():
            out.setdefault(match.open_item_id, []).append(match)
    return out


def last_paid(matches: Iterable[OpenItemMatch]) -> Paid | None:
    """The day of the LAST confirmed match (the part that closed the item); the id breaks a tie so it is stable."""
    last = max(matches, key=lambda m: (m.matched_on, m.id), default=None)
    return Paid(last.matched_on, last.ledger_row_id) if last else None


async def _jobs(db: AsyncSession, org_id: str, job_ids: set[str]) -> dict[str, tuple[str, date]]:
    out: dict[str, tuple[str, date]] = {}
    for part in chunks(sorted(job_ids)):
        rows = await db.execute(
            select(AnalysisJob.id, AnalysisJob.filename, AnalysisJob.created_at)
            .where(AnalysisJob.org_id == org_id, AnalysisJob.id.in_(part))
        )
        for job_id, filename, created in rows:
            out[job_id] = (filename, created.date())
    return out


async def invoice_sources(db: AsyncSession, org_id: str, items: Sequence[OpenItem]) -> dict[str, dict[str, Any]]:
    """Per item id: the file it was read from and the day it was uploaded. An item with no file is absent."""
    jobs = await _jobs(db, org_id, {i.source_job_id for i in items if i.source_job_id})
    return {
        i.id: {"filename": jobs[i.source_job_id][0], "uploaded_on": jobs[i.source_job_id][1].isoformat()}
        for i in items if i.source_job_id in jobs
    }


async def bank_sources(db: AsyncSession, org_id: str, paid: dict[str, Paid]) -> dict[str, dict[str, Any]]:
    """Per item id: the statement file and the day of the bank line behind its last confirmed match."""
    row_ids = sorted({p.ledger_row_id for p in paid.values()})
    rows: dict[str, CanonicalTransaction] = {}
    for part in chunks(row_ids):
        found = await db.execute(select(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.id.in_(part)))
        rows.update({r.id: r for r in found.scalars()})
    jobs = await _jobs(db, org_id, {r.source_job_id for r in rows.values() if r.source_job_id})
    out: dict[str, dict[str, Any]] = {}
    for item_id, p in paid.items():
        row = rows.get(p.ledger_row_id)
        job = jobs.get(row.source_job_id) if row is not None and row.source_job_id else None
        out[item_id] = {"filename": job[0] if job else None, "line_date": p.on.isoformat()}
    return out
