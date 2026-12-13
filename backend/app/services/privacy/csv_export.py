"""The company's ledger rows and open items as CSV (owner download), streamed in chunks.

UTF-8 with a byte-order mark so Excel opens Turkish characters; `;` is not used, the separator is `,`. Amounts are plain
decimal numbers (`1234.50`, a dot, no thousands separator) with their own `currency` column, one row per record, and a
file never carries a total: money in different currencies is never added together. Dates are ISO (`2026-12-13`).
A text cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return is written with a leading apostrophe, so a
spreadsheet cannot run a bank description as a formula.
"""
from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.canonical_transaction import CanonicalTransaction as Tx
from app.models.open_item import OpenItem

BOM = "﻿"
CHUNK = 500
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")

LEDGER_COLUMNS = ["id", "date", "amount", "currency", "direction", "category", "counterparty", "description",
                  "account_code", "basis", "ledger_status", "source_type"]
OPEN_ITEM_COLUMNS = ["id", "direction", "instrument", "counterparty", "description", "document_id", "issue_date",
                     "due_date", "amount", "paid", "remaining", "currency", "status", "payment_note"]


def amount(cents: int | None) -> str:
    """Integer kurus as a plain decimal string: 123450 -> 1234.50."""
    if cents is None:
        return ""
    return str((Decimal(int(cents)) / 100).quantize(Decimal("0.01")))


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    s = str(value)
    return "'" + s if s.startswith(_FORMULA_START) else s


def _encode(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    return buf.getvalue()


async def _chunked(stmt: Any, db: AsyncSession, header: list[str], row_of: Any) -> AsyncIterator[bytes]:
    yield (BOM + _encode([header])).encode("utf-8")
    batch: list[list[str]] = []
    result = await db.stream(stmt.execution_options(yield_per=CHUNK))
    async for (obj,) in result:
        batch.append(row_of(obj))
        if len(batch) >= CHUNK:
            yield _encode(batch).encode("utf-8")
            batch = []
    if batch:
        yield _encode(batch).encode("utf-8")


def ledger_csv(db: AsyncSession, org_id: str) -> AsyncIterator[bytes]:
    stmt = select(Tx).where(Tx.org_id == org_id).order_by(Tx.transaction_date, Tx.id)
    return _chunked(stmt, db, LEDGER_COLUMNS, lambda t: [
        _text(t.id), _text(t.transaction_date), amount(t.amount_cents), _text(t.currency), _text(t.direction),
        _text(t.category), _text(t.counterparty), _text(t.description), _text(t.account_code), _text(t.basis),
        _text(t.ledger_status), _text(t.source_type)])


def open_items_csv(db: AsyncSession, org_id: str) -> AsyncIterator[bytes]:
    stmt = select(OpenItem).where(OpenItem.org_id == org_id).order_by(OpenItem.due_date, OpenItem.id)
    return _chunked(stmt, db, OPEN_ITEM_COLUMNS, lambda i: [
        _text(i.id), _text(i.direction), _text(i.instrument), _text(i.counterparty), _text(i.description),
        _text(i.document_id), _text(i.issue_date), _text(i.due_date), amount(i.amount_cents), amount(i.paid_cents),
        amount(max(0, i.amount_cents - i.paid_cents)), _text(i.currency), _text(i.status), _text(i.payment_note)])
