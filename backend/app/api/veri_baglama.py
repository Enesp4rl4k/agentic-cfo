"""Verilerimi bağla — drop files in; the system works out what they are and where they go.

POST /veri/onizle  the same files, read and shown back: what was understood, what waits, what is already
                   in the books (app/api/veri_onizleme.py). Nothing is stored.
POST /veri/ekle    one or more files, recognised and put in place
                   (app/services/ingest/ekle.py). A file that fits more than
                   one type is not saved; it is sent again with the person's
                   choice in `secimler`.
GET  /veri/turler  the types a person can choose from, in plain Turkish.

The person never picks a "source type", renames a column or reformats a
number. When the system cannot tell, it says so and asks; it does not guess.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import load_owned_job, require_writer
from app.api.auth import get_current_user
from app.api.veri_onizleme import onizle
from app.database import get_db
from app.models.user import User
from app.services.ingest.ekle import _MAX_DOSYA, Sahip, dosyalari_ekle, secilebilir_turler
from app.services.usage_meter import MeteringUnavailable, UsageLimitExceeded, check_upload_limit

router = APIRouter()


@router.get("/veri/turler")
async def veri_turleri(current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    return {"data": secilebilir_turler(), "error": None}


async def _istek(files: list[UploadFile], secimler: str | None) -> tuple[list[tuple[str, bytes]], dict[str, str]]:
    if len(files) > _MAX_DOSYA:
        raise HTTPException(status_code=400, detail=f"Bir seferde en fazla {_MAX_DOSYA} dosya ekleyin.")
    try:
        secim: dict[str, str] = json.loads(secimler) if secimler else {}
        if not isinstance(secim, dict):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="secimler bir {dosya adı: tür} nesnesi olmalı.") from exc
    return [(f.filename or "dosya", await f.read()) for f in files], secim


async def _kota_acik_mi(db: AsyncSession, user: User) -> None:
    """The monthly file limit, asked BEFORE a file is read for a preview: a company whose allowance is used up is told
    at once, not after the statement was read and shown back (nothing is counted here; `POST /veri/ekle` counts)."""
    if not user.org_id:
        return
    try:
        await check_upload_limit(str(user.org_id), db)
    except MeteringUnavailable as exc:  # fail closed, as the upload gate does
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Kullanım sayacı şu an okunamıyor; yükleme geçici olarak durduruldu. Lütfen tekrar deneyin.",
        ) from exc
    except UsageLimitExceeded as exc:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail={
            "error": "plan_limit_exceeded", "message": str(exc), "resource": exc.resource,
            "plan": exc.plan, "used": exc.current, "limit": exc.limit,
        }) from exc


@router.post("/veri/onizle", dependencies=[Depends(require_writer)])
async def veri_onizle(
    files: list[UploadFile] = File(..., description="Bir ya da daha fazla dosya"),
    secimler: str | None = Form(default=None, description='{"dosya adı": "tür"} — belirsiz dosyalar için'),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """What the system understood of each file, BEFORE anything is stored. Writes nothing; sends nothing to a model.

    The write is `POST /veri/ekle` with the same files (and `imzalar`, the `imza` of each preview, so a file changed in
    between is refused). A file that is not a bank statement answers `dogrudan`: no preview, it is added as before."""
    await _kota_acik_mi(db, current_user)
    okunan, secim = await _istek(files, secimler)
    return {"data": await onizle(db, Sahip.kullanici(current_user), okunan, secim), "error": None}


@router.post("/veri/ekle",
    dependencies=[Depends(require_writer)], status_code=status.HTTP_201_CREATED)
async def veri_ekle(
    files: list[UploadFile] = File(..., description="Bir ya da daha fazla dosya"),
    secimler: str | None = Form(default=None, description='{"dosya adı": "tür"} — belirsiz dosyalar için'),
    job_id: str | None = Form(default=None, description="Alan dosyalarının ekleneceği analiz; boşsa en son analiz"),
    imzalar: str | None = Form(default=None, description='{"dosya adı": "sha256"} — önizlemede gösterilen imzalar; uyuşmayan dosya eklenmez'),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    okunan, secim = await _istek(files, secimler)
    if imzalar:
        try:
            beklenen = json.loads(imzalar)
            if not isinstance(beklenen, dict):
                raise ValueError
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="imzalar bir {dosya adı: sha256} nesnesi olmalı.") from exc
        degisen = [ad for ad, veri in okunan if ad in beklenen and beklenen[ad] != hashlib.sha256(veri).hexdigest()]
        if degisen:
            raise HTTPException(status_code=409, detail=(
                "Bu dosya önizlemeden sonra değişmiş, eklenmedi: " + ", ".join(degisen) + ". Dosyayı yeniden seçip önizleyin."))

    # Checked before anything is saved: a job that is not the caller's is a 404
    # for the whole request, not after the first files are stored.
    istenen = await load_owned_job(db, job_id, current_user) if job_id else None
    return {"data": await dosyalari_ekle(db, Sahip.kullanici(current_user), okunan, secim, istenen), "error": None}
