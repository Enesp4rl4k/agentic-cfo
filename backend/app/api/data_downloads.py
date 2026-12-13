"""Owner-only CSV downloads of the company's own books, next to the full export.

  GET /privacy/downloads/ledger.csv      every ledger row of the caller's company
  GET /privacy/downloads/open-items.csv  every open invoice / cheque / note of the caller's company

Owner only, like `POST /privacy/exports`; the rows are selected WHERE org_id == the caller's company, so another
company's rows can never appear. Format rules (BOM, ISO dates, plain numbers, no totals): `services/privacy/csv_export`.
"""
from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.api.privacy_data import _owner_org
from app.core.http_headers import content_disposition
from app.database import get_db
from app.models.user import User
from app.services.privacy import csv_export

router = APIRouter()


def _csv(body: AsyncIterator[bytes], filename: str) -> StreamingResponse:
    return StreamingResponse(body, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": content_disposition(filename), "Cache-Control": "private, no-store"})


@router.get("/privacy/downloads/ledger.csv")
async def ledger_csv(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> StreamingResponse:
    org_id = await _owner_org(db, current_user)
    return _csv(csv_export.ledger_csv(db, org_id), "defter.csv")


@router.get("/privacy/downloads/open-items.csv")
async def open_items_csv(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> StreamingResponse:
    org_id = await _owner_org(db, current_user)
    return _csv(csv_export.open_items_csv(db, org_id), "acik-kalemler.csv")
