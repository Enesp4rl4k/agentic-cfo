"""Müşavir aylık paketi: the month-end workbook an accountant asks a company for.

GET  /musavir-paketi/onizleme?ay=YYYY-MM   what the package holds: row counts per sheet and the missing list (reads only)
POST /musavir-paketi/indir                 the workbook for the month, as an .xlsx download

Who: an owner, admin, CFO or accountant (`smmm`) of the company the caller is acting in (`require_writer`); a viewer or
an analyst is refused. An accountant switched into a client generates that client's package, never another company's:
every read is scoped to the caller's acting organisation.

The download is a POST so that every generation lands in the audit log (`middleware/audit.py`: who, when, which
month): the same place the company's other exports are recorded. It decides nothing and writes nothing else, so it is
listed in `NOT_A_DECISION` of `tests/test_decision_coverage.py` with that reason.

Nothing is e-mailed from here. "Müşavire gönder" is a follow-up on the outbox (`services/outbox.py`).
"""
from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import require_writer
from app.core.http_headers import content_disposition
from app.database import get_db
from app.models.user import User
from app.services.musavir_paketi import excel, paket
from app.services.musavir_paketi.modeller import PaketHatasi

router = APIRouter()
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_DOSYA_DISI = re.compile(r"[^0-9A-Za-z_-]+")


class PaketIstegi(BaseModel):
    ay: str = Field(min_length=7, max_length=7, description="YYYY-AA")


async def _hazirla(db: AsyncSession, user: User, ay: str) -> paket.Paket:
    try:
        return await paket.hazirla(db, user, ay)
    except PaketHatasi as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.get("/musavir-paketi/onizleme", responses={400: {"description": "No organisation, or a malformed month."}})
async def paket_onizleme(
    ay: str = Query(..., description="YYYY-AA"),
    user: User = Depends(require_writer), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Row counts per sheet and the missing list for the month, before anything is downloaded."""
    return {"data": paket.onizleme(await _hazirla(db, user, ay)), "error": None}


@router.post("/musavir-paketi/indir", responses={413: {"description": "The month is larger than a package can hold."}})
async def paket_indir(
    body: PaketIstegi, user: User = Depends(require_writer), db: AsyncSession = Depends(get_db),
) -> Response:
    """The workbook of the month. The same package the preview described."""
    hazir = await _hazirla(db, user, body.ay)
    veri = await asyncio.to_thread(excel.yaz, hazir)
    ad = _DOSYA_DISI.sub("-", str(hazir.kapak["sirket"]).replace(" ", "-")).strip("-")[:40] or "sirket"
    return Response(content=veri, media_type=XLSX, headers={
        "Content-Disposition": content_disposition(f"musavir-paketi-{ad}-{hazir.ay}.xlsx"),
        "Content-Length": str(len(veri)), "Cache-Control": "private, no-store",
    })
