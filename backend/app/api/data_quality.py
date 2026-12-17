"""
Data Quality API — CSV validation endpoints (DQ-1, DQ-2, DQ-3)

Endpoints
---------
POST /data-quality/validate
    Upload a CSV file for validation WITHOUT starting analysis.
    Returns ValidationResult with health score, column mapping, issues.

POST /data-quality/validate-and-upload
    Validate first, then start analysis if score >= threshold.
    Returns both validation result + job_id (if created).

GET  /data-quality/field-mapping-hints
    Returns all supported field names and their CSV column aliases.
    Used by the frontend Auto-mapping UI (DQ-2).

POST /data-quality/accept-mapping
    Accept a user-confirmed column mapping and start analysis.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import require_writer
from app.api.auth import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models.decision import DecidedVia, DecisionKind
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.csv_validator import FIELD_MAP_CANDIDATES, CSVValidator
from app.services.decisions import record_decision
from app.services.ingest.upload_limits import UploadLimitError, acheck_upload_bytes
from app.services.smmm_clients import ClientNotOwned, assert_owns_client

logger = logging.getLogger(__name__)
router = APIRouter(tags=["data-quality"])

# Minimum health score to auto-proceed to analysis
MIN_AUTO_PROCEED_SCORE = 40


# ── Request / Response models ─────────────────────────────────────────────────

class AcceptMappingRequest(BaseModel):
    """User-confirmed column mapping to override auto-detection."""
    job_id: str | None = None
    filename: str
    column_mapping: dict[str, str]   # system_field → csv_column_name
    # Raw CSV content (base64 if binary, or plain text)
    csv_content: str
    encoding: str = "utf-8"
    # Which of an accountant's clients this file belongs to. The mapping step
    # is where the UI's upload actually completes, so the client has to survive
    # it or the attribution is lost between the two halves of one upload.
    client_id: str | None = None


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/data-quality/validate")
async def validate_csv(
    file: UploadFile = File(description="CSV file to validate"),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Validate a CSV file and return data quality report.
    Does NOT create an analysis job.

    Use this endpoint to show users a preview of data quality issues
    before they commit to uploading.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Dosya adı gereklidir.")

    ext = file.filename.lower().rsplit(".", 1)[-1] if "." in file.filename else ""
    if ext not in ("csv", "txt", "tsv"):
        raise HTTPException(
            status_code=400,
            detail=f"Sadece CSV dosyaları doğrulanabilir. Alınan: .{ext}"
        )

    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    file_bytes = await file.read()
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Dosya çok büyük. Maksimum: {settings.max_upload_size_mb}MB"
        )

    try:
        await acheck_upload_bytes("csv", file_bytes)
    except UploadLimitError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    try:
        result = CSVValidator.validate(file_bytes, filename=file.filename)
    except Exception:
        logger.exception("CSV doğrulaması başarısız org=%s", user.org_id)
        raise HTTPException(
            status_code=422,
            detail="Dosya doğrulanamadı. Dosyanın geçerli bir CSV olduğunu kontrol edin.",
        )

    return {
        "data": result.to_dict(),
        "error": None,
    }


async def _open_item_list(file_bytes: bytes, filename: str, ext: str):
    """The recognition of the file when it is an open receivable / payable list, else None (every other file keeps its path)."""
    import asyncio

    from app.services.ingest import schemas as S
    from app.services.ingest.recognize import KESIN, tani

    if ext not in ("csv", "xlsx"):
        return None
    tanima = await asyncio.to_thread(tani, file_bytes, filename)
    return tanima if tanima.durum == KESIN and tanima.tur == S.ACIK_KALEM else None


@router.post("/data-quality/validate-and-upload",
    dependencies=[Depends(require_writer)])
async def validate_and_upload(
    file: UploadFile = File(description="CSV file to validate and optionally analyze"),
    min_score: int = MIN_AUTO_PROCEED_SCORE,
    force: bool = False,
    # The UI posts here rather than to /upload, so without this an accountant's
    # upload lands unattributed — the same divergence between these two routes
    # that once left every UI upload unqueued.
    client_id: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Two-phase upload:
    1. Validate the CSV and return data quality report.
    2. If health_score >= min_score (or force=True), create analysis job.

    Returns:
        validation: full ValidationResult
        job_id: str | None — only set if analysis was started
        started: bool
        blocked_reason: str | None — why analysis was not started
    """
    import io as _io

    from app.services.upload_service import (
        FileValidationError,
        create_analysis_job,
        get_extension,
        stream_to_disk,
        validate_extension,
    )

    if not file.filename:
        raise HTTPException(status_code=400, detail="Dosya adı gereklidir.")

    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    file_bytes = await file.read()
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Dosya çok büyük. Maksimum: {settings.max_upload_size_mb}MB"
        )

    try:
        await acheck_upload_bytes(get_extension(file.filename), file_bytes)
    except UploadLimitError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    # The same plan gate as POST /upload (the browser posts here, not there): refused before any work is done.
    if user.org_id:
        from app.services.usage_meter import (
            MeteringUnavailable,
            UsageLimitExceeded,
            check_upload_limit,
        )

        try:
            await check_upload_limit(str(user.org_id), db)
        except MeteringUnavailable as exc:  # fail closed: a limit that cannot be counted is not "0 used"
            raise HTTPException(
                status_code=503,
                detail="Kullanım sayacı şu an okunamıyor; yükleme geçici olarak durduruldu. Lütfen tekrar deneyin.",
            ) from exc
        except UsageLimitExceeded as exc:
            raise HTTPException(
                status_code=402,
                detail={"error": "plan_limit_exceeded", "message": str(exc), "resource": exc.resource,
                        "plan": exc.plan, "used": exc.current, "limit": exc.limit},
            ) from exc

    # Phase 1: validate
    ext = get_extension(file.filename)
    validation_result = None
    if ext == "csv":
        try:
            validation_result = CSVValidator.validate(file_bytes, filename=file.filename)
        except Exception as e:
            logger.warning("CSV validation failed (non-fatal): %s", e)

    # A table with no date or amount column, or no rows, is refused like an empty file: the same Turkish
    # panel, no job, nothing sent to a model. `force` does not override it: there is nothing to read.
    refused = None
    if validation_result is not None:
        import asyncio

        from app.services.ingest.tablo_kontrol import okunamayan_satirlar
        from app.services.sheet_isolation import SheetOkunamadi, read_sheets

        try:  # the uploaded bytes are parsed in the isolated child, with its caps, never here
            sheets = await asyncio.to_thread(read_sheets, file_bytes, "csv")
        except SheetOkunamadi:
            sheets = []  # a limit or a damaged file is the door's to answer; this check only adds a refusal
        refused = okunamayan_satirlar(sheets[0][1]) if sheets else None
        if refused is not None:
            validation_result.health_score, validation_result.health_label = 0, "critical"
            validation_result.summary = refused.message()
            validation_result.score_breakdown = {**validation_result.score_breakdown, "unreadable_table": 100}

    # Phase 2: decide whether to start analysis
    job_id: str | None = None
    if client_id:
        try:
            client_id = await assert_owns_client(db, str(user.id), client_id)
        except ClientNotOwned as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    started = False
    dispatch = "not_requested"
    blocked_reason: str | None = None

    should_proceed = refused is None and (force or (
        validation_result is None or
        validation_result.health_score >= min_score
    ))

    if refused is not None:
        blocked_reason = refused.message()
    elif not should_proceed:
        assert validation_result is not None  # guaranteed by should_proceed logic
        blocked_reason = (
            f"Dosyanın veri kalitesi çok düşük ({validation_result.health_score}/100; en az {min_score} gerekir). "
            "Dosyayı düzeltip yeniden yükleyin ya da yine de yüklemeyi seçin."
        )
    elif (open_items := await _open_item_list(file_bytes, file.filename, ext)) is not None:
        # An open receivable / payable list is read by the reader behind "Verilerimi bağla" (`ingest.ekle`), not as a
        # table of transactions: read as one, its amounts came out as kuruş text and a USD row lost its currency.
        from app.services.ingest.ekle import EKLENDI, Sahip, _analizi_baslat, _finansal_ekle

        added = await _finansal_ekle(
            file_bytes, file.filename, open_items, Sahip.kullanici(user), db, smmm_client_id=client_id
        )
        if added["durum"] != EKLENDI:
            blocked_reason = added["mesaj"]
        else:
            job_id = added["job_id"]
            dispatch, message = await _analizi_baslat(job_id)
            started = dispatch in ("queued", "inline")
            if dispatch == "failed":
                from app.services.job_state import ENQUEUE_FAILED_MESSAGE, fail_unqueued_job

                await fail_unqueued_job(db, job_id, str(user.org_id) if user.org_id else None)
                blocked_reason = ENQUEUE_FAILED_MESSAGE
            elif not started:
                blocked_reason = message
    else:
        # Create analysis job (same as /upload endpoint)
        try:
            # Re-wrap bytes as UploadFile-compatible object for stream_to_disk
            fake_file = UploadFile(
                filename=file.filename,
                file=_io.BytesIO(file_bytes),
            )
            validate_extension(ext)
            upload_result = await stream_to_disk(fake_file, ext, settings.max_upload_size_mb)
            job = await create_analysis_job(
                result=upload_result,
                user_id=user.id,
                org_id=user.org_id,
                db=db,
                smmm_client_id=client_id,
            )
            job_id = job.id
            if user.org_id:  # counted before the analysis starts, as POST /upload does (see usage_meter.return_upload)
                from app.services.usage_meter import meter_upload

                await meter_upload(db, str(user.org_id), str(job.id))

            # Queue the analysis. The comment above says "same as /upload" and
            # the job creation was indeed copied — the enqueue was not, so every
            # file uploaded through the UI (which posts here, not to /upload)
            # created a job that sat pending forever while `started: true` said
            # otherwise. Nothing caught it because the API path, which every
            # test and the golden-path script use, is /upload.
            if settings.auto_enqueue_analysis_on_upload:
                try:
                    from app.worker import enqueue_analysis

                    # "queued" or "inline": an inline run dies with the process
                    # and is never retried, so the two are not the same promise.
                    dispatch = await enqueue_analysis(job.id)
                    started = True
                except Exception:
                    # The upload itself succeeded; the user can retrigger. Say so
                    # rather than reporting a start that did not happen.
                    logger.exception("Analysis enqueue failed for job=%s", job.id)
                    dispatch = "failed"
                    from app.services.job_state import ENQUEUE_FAILED_MESSAGE, fail_unqueued_job

                    await fail_unqueued_job(db, job.id, str(user.org_id) if user.org_id else None)
                    blocked_reason = ENQUEUE_FAILED_MESSAGE
            else:
                blocked_reason = (
                    "Dosya yüklendi. Otomatik analiz kapalı, analizi elle başlatın."
                )
        except FileValidationError as exc:
            blocked_reason = str(exc)
        except Exception as exc:
            logger.error("Upload failed after validation: %s", exc)
            blocked_reason = "Dosya yüklenemedi. Lütfen biraz sonra tekrar deneyin; sorun sürerse bize yazın."  # never the exception's own text

    return {
        "data": {
            "validation": validation_result.to_dict() if validation_result else None,
            "job_id": job_id,
            "started": started,
            # queued | inline | failed | not_requested — `started` cannot tell a
            # durable job from one running in this process.
            "dispatch": dispatch,
            "durable": dispatch == "queued",
            "blocked_reason": blocked_reason,
        },
        "error": None,
    }


@router.get("/data-quality/field-mapping-hints")
async def get_field_mapping_hints(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Return all supported system field names and their recognized CSV column aliases.
    Used by the frontend Auto-mapping UI (DQ-2).
    """
    return {
        "data": {
            "fields": [
                {
                    "field": field_name,
                    "required": field_name in ("date", "amount"),
                    "aliases": aliases,
                    "description": _field_description(field_name),
                }
                for field_name, aliases in FIELD_MAP_CANDIDATES.items()
            ]
        },
        "error": None,
    }


@router.post("/data-quality/accept-mapping",
    dependencies=[Depends(require_writer)])
async def accept_column_mapping(
    body: AcceptMappingRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Accept user-confirmed column mapping and start analysis.
    Called after the user reviews and adjusts the auto-detected mapping in the UI (DQ-2).
    """
    if not user.org_id:
        raise HTTPException(status_code=400, detail="Bu işlem için bir şirket gerekli.")
    if body.client_id:
        try:
            body.client_id = await assert_owns_client(
                db, str(user.id), body.client_id
            )
        except ClientNotOwned as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    import base64
    import io as _io

    from app.services.upload_service import (
        FileValidationError,
        create_analysis_job,
        get_extension,
        stream_to_disk,
        validate_extension,
    )

    # Decode CSV content
    try:
        try:
            csv_bytes = base64.b64decode(body.csv_content)
        except Exception:
            csv_bytes = body.csv_content.encode(body.encoding, errors="replace")
    except Exception:
        logger.exception("CSV içeriği okunamadı org=%s", user.org_id)
        raise HTTPException(
            status_code=400,
            detail="CSV içeriği okunamadı. Karakter kodlamasını kontrol edin.",
        )

    ext = get_extension(body.filename)
    if ext != "csv":
        raise HTTPException(status_code=400, detail="Sadece CSV dosyaları desteklenir.")

    settings = get_settings()

    try:
        fake_file = UploadFile(
            filename=body.filename,
            file=_io.BytesIO(csv_bytes),
        )
        validate_extension(ext)
        upload_result = await stream_to_disk(fake_file, ext, settings.max_upload_size_mb)

        # The job, the confirmed mapping and the decision that records who confirmed it commit together.
        job = await create_analysis_job(
            result=upload_result,
            user_id=user.id,
            org_id=user.org_id,
            db=db,
            smmm_client_id=body.client_id,
            commit=False,
        )
        if body.column_mapping:
            job.result_metadata = {**(job.result_metadata or {}), "column_mapping": body.column_mapping}
        await record_decision(
            db, org_id=str(user.org_id), kind=DecisionKind.COLUMN_MAPPING_ACCEPTANCE, target_type="analysis_job",
            target_id=str(job.id), outcome="accepted", decided_via=DecidedVia.HUMAN, decided_by=str(user.id),
            after={"column_mapping": dict(list(body.column_mapping.items())[:40]),
                   "acting_role": await acting_role(db, user)},
        )
        await db.commit()

    except FileValidationError as exc:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        await db.rollback()
        logger.exception("Sütun eşlemesi kabulü başarısız org=%s", user.org_id)
        raise HTTPException(
            status_code=500,
            detail="Sütun eşlemesi kaydedilemedi. Lütfen biraz sonra yeniden deneyin.",
        )

    return {
        "data": {
            "job_id": job.id,
            "column_mapping": body.column_mapping,
            "status": job.status,
        },
        "error": None,
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _field_description(field_name: str) -> str:
    descriptions = {
        "date":        "İşlem tarihi (zorunlu)",
        "amount":      "İşlem tutarı (zorunlu)",
        "description": "İşlem açıklaması / narrasyon",
        "category":    "Kategori veya hesap kodu",
        "reference":   "Referans / fiş / fatura numarası",
    }
    return descriptions.get(field_name, field_name)
