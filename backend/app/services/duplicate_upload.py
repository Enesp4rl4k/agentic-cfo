"""An upload that adds nothing: every row of it is already in the company's ledger.

The same statement uploaded twice is read again and analysed again, and the second analysis can be held by the
confidence gate like any other (unconfirmed currency, a weak step). But there is nothing for a person to approve:
appending it to the ledger writes no row (`ledger.append_job`, rows are their content) and the company's picture,
which is read from the ledger, does not move. A card asking for approval of a file that changes nothing is a question
with no consequence, so such a run completes instead of waiting. The upload preview already says so in advance
("Daha önce yüklenmiş N, yeni 0": `api/veri_onizleme`); this is the same count, read at the end of the run.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession


async def adds_no_rows(db: AsyncSession, org_id: str | None, rows: list[dict[str, Any]]) -> bool:
    """True when `rows` (the rows this run booked) all stand in the ledger already. False for no rows, a row with
    no readable date (it would be set aside, not matched), or no organisation."""
    if not org_id or not rows:
        return False
    from app.services.ingest.persist import build_transaction
    from app.services.ledger import record_ids
    from app.services.ledger_documents import existing_rows, load_aliases

    ids, no_date = record_ids(org_id, [build_transaction("tekrar", r) for r in rows], await load_aliases(db, org_id))
    if no_date or not ids:
        return False
    return len(await existing_rows(db, org_id, [i for i, _ in ids])) == len(ids)
