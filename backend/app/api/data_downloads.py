"""CSV downloads: the owner's own books (next to the full export), and the cash radar's weekly table.

  GET /privacy/downloads/ledger.csv      every ledger row of the caller's company
  GET /privacy/downloads/open-items.csv  every open invoice / cheque / note of the caller's company

Owner only, like `POST /privacy/exports`; the rows are selected WHERE org_id == the caller's company, so another
company's rows can never appear.

  GET /ledger/cash-radar.csv             the 13 weeks `GET /ledger/cash-radar` answers, for whoever may read that
                                         (any member, the read-only accountant included)

Format rules (BOM, ISO dates, plain numbers, no totals): `services/privacy/csv_export`.
"""
from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.api.ledger import _org, radar_payload
from app.api.privacy_data import _owner_org
from app.core.clock import business_now
from app.core.http_headers import content_disposition
from app.database import get_db
from app.models.user import User
from app.services.cash_radar_csv import radar_csv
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


@router.get("/ledger/cash-radar.csv", responses={400: {"description": "The user has no organisation."}})
async def cash_radar_csv(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Response:
    _, payload = await radar_payload(db, _org(current_user))
    return Response(radar_csv(payload, business_now()), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": content_disposition(f"nakit-radari-{payload['anchor_date']}.csv"),
        "Cache-Control": "private, no-store"})
