"""Open invoices that were uploaded but are held for one answer: "who pays whom?" (`held_direction`, OPEN_ITEMS).

While that question is unanswered the rows are in no figure and open no open item, so every screen that would say "no
open invoices", "no receivables" or "nobody to call" would be saying "no" about something it only does not know.
This module is the one place that counts them, so each of those sentences can first ask here and say instead:
"16 fatura yüklendi; yönü belirtilmediği için hesaba katılmadı." with the way to answer.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import held_direction

QUESTION_PATH = "/bekleyen-kayitlar"
OPEN_ITEMS = "open_items"  # `app.services.ingest.rows.OPEN_ITEMS`: `direction_question["document_kind"]`


def sentence(count: int) -> str:
    return f"{count} fatura yüklendi; yönü belirtilmediği için hesaba katılmadı."


async def held_open_invoices(db: AsyncSession, org_id: str) -> dict[str, Any] | None:
    """{"count", "files", "text", "path"} of the open-invoice rows waiting for the direction answer, or None when none wait."""
    waiting = [q for q in await held_direction.list_questions(db, org_id) if (q.get("question") or {}).get("document_kind") == OPEN_ITEMS]
    count = sum(int(q["rows"]) for q in waiting)
    if not count:
        return None
    return {"count": count, "files": len(waiting), "text": sentence(count), "path": QUESTION_PATH}
