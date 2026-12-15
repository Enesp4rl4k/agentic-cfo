"""Çek ve senetlerin toplu girişi: yapıştır ya da dosya yükle, satırları gör, seçilenleri ekle.

POST /cek-senet/toplu/onizleme          pasted text, or rows the owner corrected: read and check, nothing is written
POST /cek-senet/toplu/onizleme/dosya    an .xlsx / .csv upload: read and check, nothing is written
POST /cek-senet/toplu                   write the ticked rows, in one transaction, through the single-entry function
GET  /cek-senet/toplu/sablon            the empty template (xlsx or csv) with a header row and one fake example row

Writers only, every route (a viewer or an analyst reads none of it). See `services/cek_senet_bulk.py`.
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import require_writer
from app.api.auth import get_current_user
from app.api.contract import Envelope
from app.core.clock import business_today
from app.core.http_headers import content_disposition
from app.database import get_db
from app.models.user import User
from app.services.cek_senet_bulk import (
    MAX_ROWS,
    BulkRefused,
    check_rows,
    existing_keys,
    table_from_text,
    table_rows,
    template_csv,
    template_xlsx,
    write_rows,
)

router = APIRouter()
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
_CELL = 1200   # a cell longer than the service allows is told to the owner as a row problem, not as a refused request
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class RowIn(BaseModel):
    row_no: int = Field(ge=1, le=10**6)
    instrument: str = Field(default="", max_length=_CELL)
    direction: str = Field(default="", max_length=_CELL)
    counterparty: str = Field(default="", max_length=_CELL)
    amount: str = Field(default="", max_length=_CELL)
    currency: str = Field(default="", max_length=_CELL)
    due: str = Field(default="", max_length=_CELL)
    bank: str = Field(default="", max_length=_CELL)
    number: str = Field(default="", max_length=_CELL)
    allow_duplicate: bool = False   # the owner ticked a row that may already be on the books


class PreviewIn(BaseModel):
    text: str | None = Field(default=None, max_length=300_000)   # pasted from Excel
    rows: list[RowIn] | None = Field(default=None, max_length=MAX_ROWS)   # rows the owner corrected, to be checked again


class WriteIn(BaseModel):
    rows: list[RowIn] = Field(max_length=MAX_ROWS)


class RowOut(BaseModel):
    row_no: int
    fields: dict[str, str]
    status: Literal["ok", "missing", "unreadable", "possible_duplicate"]
    messages: list[str]
    entry: dict[str, Any] | None
    duplicate_of: dict[str, Any] | None
    selected: bool
    allow_duplicate: bool


class PreviewOut(BaseModel):
    rows: list[RowOut]
    max_rows: int


class WrittenOut(BaseModel):
    count: int
    ids: list[str]


def _org(user: User) -> str:
    if not user.org_id:
        raise HTTPException(400, "Bu işlem için bir şirket gerekli.")
    return str(user.org_id)


async def _preview(db: AsyncSession, user: User, raw: list[dict[str, Any]]) -> dict[str, Any]:
    return {"data": {"rows": check_rows(raw, await existing_keys(db, _org(user))), "max_rows": MAX_ROWS}, "error": None}


@router.post(
    "/cek-senet/toplu/onizleme", dependencies=[Depends(require_writer)], response_model=Envelope[PreviewOut],
    responses={400: {"description": "The user has no organisation."}, 422: {"description": "The text cannot be read as a table."}},
)
async def post_bulk_preview(
    body: PreviewIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Read pasted text, or check rows again after the owner fixed them. Writes nothing."""
    if (body.text is None) == (body.rows is None):
        raise HTTPException(422, "Yapıştırılmış metin ya da düzeltilmiş satırlar gerekli (ikisi birden değil).")
    try:
        raw = table_from_text(body.text) if body.text is not None else [r.model_dump() for r in body.rows or []]
        return await _preview(db, user, raw)
    except BulkRefused as exc:
        raise HTTPException(422, exc.detail) from exc


@router.post(
    "/cek-senet/toplu/onizleme/dosya", dependencies=[Depends(require_writer)], response_model=Envelope[PreviewOut],
    responses={400: {"description": "The user has no organisation."}, 422: {"description": "The file cannot be read as a table."}},
)
async def post_bulk_preview_file(
    file: UploadFile = File(description=".xlsx or .csv with the template's columns"),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Read an uploaded sheet in the sandboxed reader and check its rows. Writes nothing."""
    name = (file.filename or "").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in ("xlsx", "csv", "txt"):
        raise HTTPException(422, "Yalnızca .xlsx ya da .csv dosyası yüklenebilir.")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(422, f"Dosya en çok {MAX_UPLOAD_BYTES // (1024 * 1024)} MB olabilir; satırları bölüp yükleyin.")
    try:
        return await _preview(db, user, table_rows(data, ext))
    except BulkRefused as exc:
        raise HTTPException(422, exc.detail) from exc


@router.post(
    "/cek-senet/toplu", dependencies=[Depends(require_writer)], response_model=Envelope[WrittenOut],
    responses={400: {"description": "The user has no organisation."}, 422: {"description": "A row is not ready; nothing was written."}},
)
async def post_bulk_write(
    body: WriteIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Write the ticked rows, all or none. Each goes through the same function and leaves the same record as single entry."""
    org_id = _org(user)
    try:
        ids = await write_rows(
            db, org_id=org_id, user_id=str(user.id), raw_rows=[r.model_dump() for r in body.rows], today=business_today(),
        )
        await db.commit()
    except BulkRefused as exc:
        await db.rollback()
        raise HTTPException(422, exc.detail) from exc
    except BaseException:
        await db.rollback()   # nothing half written, whatever failed
        raise
    return {"data": {"count": len(ids), "ids": ids}, "error": None}


@router.get(
    "/cek-senet/toplu/sablon", dependencies=[Depends(require_writer)],
    responses={200: {"content": {_XLSX: {}, "text/csv": {}}, "description": "The empty template."}},
)
async def get_bulk_template(fmt: Literal["xlsx", "csv"] = Query(default="xlsx", alias="format")) -> Response:
    """The template: header row, one clearly fake example row marked "örnek — silin", and (xlsx) a sheet of notes."""
    if fmt == "csv":
        return Response(template_csv(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": content_disposition("cek-senet-sablon.csv")})
    return Response(template_xlsx(), media_type=_XLSX, headers={"Content-Disposition": content_disposition("cek-senet-sablon.xlsx")})
