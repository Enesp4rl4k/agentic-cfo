"""Invoices the system counted as paid on its own: said, with their basis, and taken back by one answer.

The reconciler settles an invoice by itself where "a person would not hesitate" (`services/reconciliation.py`: the
invoice number and the exact amount, or the counterparty's name, the exact amount and only one invoice that fits).
That is a built-in rule, not a person's decision: the match has no `decided_by`. It is a documented rule and the
way back is `POST /ledger/settlements/{id}/undo`, but until now no screen said what had been counted as paid, so an
open invoice could leave the radar without the owner ever learning why.

This module is the list the week screen and the radar show: every match a rule confirmed in the last
`WINDOW_DAYS` days and nobody has answered. The system proposes, the owner decides: it lists, never decides.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import now
from app.core.currency_totals import normalise
from app.models.canonical_transaction import CanonicalTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch

WINDOW_DAYS = 30
CONFIRMED = "confirmed"


async def assumed_paid(
    db: AsyncSession, org_id: str, days: int = WINDOW_DAYS
) -> list[dict[str, Any]]:
    """Matches a built-in rule confirmed in the last `days` days (newest first), with the invoice and the bank line."""
    cutoff = now() - timedelta(days=days)
    matches = (
        (
            await db.execute(
                select(OpenItemMatch)
                .where(
                    OpenItemMatch.org_id == org_id,
                    OpenItemMatch.status == CONFIRMED,
                    OpenItemMatch.decided_by.is_(None),
                    OpenItemMatch.created_at >= cutoff,
                )
                .order_by(OpenItemMatch.created_at.desc(), OpenItemMatch.id)
            )
        )
        .scalars()
        .all()
    )
    out: list[dict[str, Any]] = []
    for m in matches:
        item = await db.get(OpenItem, m.open_item_id)
        row = await db.get(CanonicalTransaction, m.ledger_row_id)
        if item is None:
            continue
        out.append(
            {
                "id": m.id,
                "open_item_id": item.id,
                "counterparty": item.counterparty,
                "document_id": item.document_id,
                "direction": item.direction,
                "amount_cents": int(m.amount_cents),
                "currency": normalise(item.currency),
                "due_date": item.due_date.isoformat() if item.due_date else None,
                "matched_on": m.matched_on.isoformat(),
                "basis": m.method,
                "bank_description": row.description if row is not None else None,
                "settles_fully": item.status == "settled",
                "decided_by_person": False,
            }
        )
    return out
