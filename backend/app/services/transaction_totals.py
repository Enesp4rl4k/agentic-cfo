"""What every row of one analysis adds up to, per currency: the totals beside the transactions list.

The list is paged; a total summed from one page is the total of that page. The screen asked for 2000 rows and added
them up itself, so a job with more showed money in / out / net of its newest 2000 rows with nothing saying so. These
totals come from one grouped query over the whole job instead. Currencies are never added together (see
`app/core/currency_totals.py`): one line per currency, and a row that names none is its own line ("").
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.currency_totals import normalise
from app.models.transaction import Transaction


async def job_currency_totals(db: AsyncSession, job_id: str) -> list[dict[str, Any]]:
    """[{currency, cash_in_cents, cash_out_cents, rows}] over every transaction of the job, sorted by currency.

    `income` is money in and `expense` money out, as the list shows them; a row of any other type is counted in
    `rows` and in neither sum."""
    grouped = (await db.execute(
        select(Transaction.currency, Transaction.type, func.count(), func.coalesce(func.sum(Transaction.amount_kurus), 0))
        .where(Transaction.job_id == job_id)
        .group_by(Transaction.currency, Transaction.type)
    )).all()
    lines: dict[str, dict[str, Any]] = {}
    for currency, kind, rows, kurus in grouped:
        code = normalise(currency)   # "usd" and "USD" are one currency: merged here, after the per-currency grouping
        line = lines.setdefault(code, {"currency": code, "cash_in_cents": 0, "cash_out_cents": 0, "rows": 0})
        line["rows"] += int(rows)
        if kind == "income":
            line["cash_in_cents"] += int(kurus)
        elif kind == "expense":
            line["cash_out_cents"] += int(kurus)
    return [lines[code] for code in sorted(lines)]
