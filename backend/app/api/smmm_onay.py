"""
SMMM Onay Workflow API — MUHASEBE-4

Agent hazırlar → SMMM görür → tek tıkla onaylar / düzeltir / reddeder.

Endpoints:
  GET  /smmm/onay/queue          → Bekleyen onay listesi
  GET  /smmm/onay/queue/{job_id} → Belirli iş için bekleyen onaylar
  GET  /smmm/onay/package/{job_id} → SMMM paket özeti (review/failed/canonical)
  POST /smmm/onay/{kayit_id}/onayla   → Onayla
  POST /smmm/onay/{kayit_id}/duzeltle → Hesap kodunu düzelterek onayla
  POST /smmm/onay/{kayit_id}/reddet   → Reddet
  GET  /smmm/onay/stats          → Onay istatistikleri
  POST /smmm/onay/toplu-onayla   → Birden fazla kaydı toplu onayla
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import NOT_FOUND, can_access, ensure_tenant, load_owned_job, owned_job
from app.api.access import require_smmm as _require_smmm
from app.api.auth import get_current_user
from app.api.deps_regional import require_tr_pack
from app.core import degraded
from app.database import get_db
from app.models.analysis_job import AnalysisJob
from app.models.smmm_onay import OnayDurumu, SMMMOnayKaydi
from app.models.user import User
from app.services.acting_role import acting_role
from app.services.smmm_onay_decisions import (
    record_month_close,
    record_onay,
    record_rule_revoked,
    require_authority,
)

router = APIRouter(dependencies=[Depends(require_tr_pack)])
logger = logging.getLogger(__name__)


def _user_id(user: User) -> str:
    return str(user.id)


# ── Request schemas ──────────────────────────────────────────────────────────

class OnaylaRequest(BaseModel):
    onay_notu: str | None = Field(None, description="Opsiyonel onay notu")


class DuzelRequest(BaseModel):
    hesap_kodu:  str = Field(..., description="Yeni hesap kodu (örn: 320)")
    hesap_adi:   str = Field(..., description="Yeni hesap adı")
    aciklama:    str | None = Field(None, description="Düzeltme gerekçesi")


class ReddetRequest(BaseModel):
    neden: str = Field(..., description="Red gerekçesi (zorunlu)")


class TopluOnayRequest(BaseModel):
    kayit_idler: list[str] = Field(..., description="Onaylanacak kayıt ID'leri")
    onay_notu:   str | None = None


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _entry(db: AsyncSession, kayit_id: str) -> SMMMOnayKaydi:
    """By id; the caller must still prove whose it is (`load_owned_job`): any user could otherwise decide any entry."""
    kayit = await db.get(SMMMOnayKaydi, kayit_id)
    if not kayit:
        raise HTTPException(status_code=404, detail="Onay kaydı bulunamadı")
    return kayit


async def _decidable(db: AsyncSession, kayit: SMMMOnayKaydi, user: User) -> None:
    """409 if the entry was already answered, 403 if the user's role may not decide it."""
    if kayit.durum != OnayDurumu.BEKLIYOR:
        raise HTTPException(status_code=409, detail=f"Kayıt zaten işlendi: {kayit.durum}")
    await require_authority(db, user, kayit)


def _kayit_to_dict(k: SMMMOnayKaydi, v: Any = None) -> dict[str, Any]:
    """`v` is the caller's `approval_authority.Verdict` for this row, if known."""
    return {
        "id":                    k.id,
        "job_id":                k.job_id,
        "org_id":                k.org_id,
        "kayit_id":              k.kayit_id,
        "durum":                 k.durum,
        "tx_description":        k.tx_description,
        # Kuruş. It was lira as a float, and `if k.tx_amount_try` turned 0 into null.
        "tx_amount_kurus":       k.tx_amount_kurus,
        "tx_tarih":              k.tx_tarih.isoformat() if k.tx_tarih else None,
        "otomatik_hesap_kodu":   k.otomatik_hesap_kodu,
        "otomatik_confidence":   float(k.otomatik_confidence) if k.otomatik_confidence else None,
        "otomatik_yontem":       k.otomatik_yontem,
        "onay_neden":            k.onay_neden,
        # Evidence level, what matched and the measured accuracy behind the
        # confidence number. None for entries journalled before it existed.
        "guven":                 (k.orijinal_kayit or {}).get("guven") or None,
        "orijinal_kayit":        k.orijinal_kayit,
        "duzeltilmis_hesap_kodu": k.duzeltilmis_hesap_kodu,
        "duzeltilmis_hesap_adi": k.duzeltilmis_hesap_adi,
        "duzeltme_aciklama":     k.duzeltme_aciklama,
        "onaylayan_user_id":     k.onaylayan_user_id,
        "onay_zamani":           k.onay_zamani.isoformat() if k.onay_zamani else None,
        "onay_notu":             k.onay_notu,
        "created_at":            k.created_at.isoformat(),
        "updated_at":            k.updated_at.isoformat(),
        # Whether the *caller's* role may decide this entry, and if not why —
        # the same rule the routes enforce, so the page does not copy it.
        "karar_verebilir":       None if v is None else v.allowed,
        "karar_engeli":          (v.reason or None) if v is not None else None,
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────

class DonemKilitRequest(BaseModel):
    donem: str = Field(..., description="Kapatılacak dönem, YYYY-AA (ör. 2026-01)")


@router.get("/smmm/donem-kilitleri")
async def donem_kilitleri(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Bu şirketin kapatılmış dönemleri, en yeniden."""
    from app.models.donem_kilidi import DonemKilidi

    if not current_user.org_id:
        return {"data": {"donemler": []}, "error": None}
    rows = (
        await db.execute(
            select(DonemKilidi)
            .where(DonemKilidi.org_id == str(current_user.org_id))
            .order_by(DonemKilidi.donem.desc())
        )
    ).scalars().all()
    return {
        "data": {"donemler": [
            {"donem": r.donem, "kilitleyen_user_id": r.kilitleyen_user_id,
             "kilitlendi": r.created_at.isoformat() if r.created_at else None}
            for r in rows
        ]},
        "error": None,
    }


@router.post("/smmm/donem-kilitleri", dependencies=[Depends(_require_smmm)])
async def donem_kapat(
    req:          DonemKilitRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Dönemi kapat: o ayın defter satırları bundan sonra değişmez.

    O aya ait sonradan gelen bir kayıt, ilk açık aya düzeltme olarak yazılır ve hangi
    kapalı döneme ait olduğu saklanır. Karar verebilen bir rol gerektirir.
    """
    from app.services.approval_authority import karar_verebilir_rol
    from app.services.donem_kilidi import DonemHatasi, kilitle

    if not karar_verebilir_rol(await acting_role(db, current_user)):
        raise HTTPException(status_code=403, detail="Bu rol dönem kapatamaz.")
    if not current_user.org_id:
        raise HTTPException(status_code=400, detail="Organizasyona üye değilsiniz.")
    try:
        kilit = await kilitle(db, str(current_user.org_id), req.donem, _user_id(current_user))
    except DonemHatasi as exc:
        kod = 409 if "zaten" in str(exc) else 422
        raise HTTPException(status_code=kod, detail=str(exc)) from exc
    await record_month_close(db, current_user, kilit)
    await db.commit()
    return {"data": {"donem": kilit.donem, "kilitleyen_user_id": kilit.kilitleyen_user_id},
            "error": None}


@router.get("/smmm/kurallar")
async def ogrenilmis_kurallar(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Ajanın bu şirketin muhasebecisinden öğrendikleri ve hangisinin yürürlükte olduğu."""
    from app.services.accounting.ogrenilmis_kural import satirlari_listele

    org_id = str(current_user.org_id) if current_user.org_id else None
    return {"data": {"kurallar": await satirlari_listele(db, org_id)}, "error": None}


@router.delete("/smmm/kurallar/{kural_id}", dependencies=[Depends(_require_smmm)])
async def ogrenilmis_kural_sil(
    kural_id:     str,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Öğrenilmiş bir kuralı geri al. Kayıt karar verebilen bir rol gerektirir.

    Başka şirketin kuralı, olmayan bir kuralla aynı 404'ü verir.
    """
    from app.models.smmm_hesap_kurali import SMMMHesapKurali
    from app.services.approval_authority import karar_verebilir_rol

    kural = await db.get(SMMMHesapKurali, kural_id)
    if kural is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    ensure_tenant(current_user, org_id=kural.org_id)
    if not karar_verebilir_rol(await acting_role(db, current_user)):
        raise HTTPException(status_code=403, detail="Bu rol öğrenilmiş kuralı silemez.")
    await record_rule_revoked(db, current_user, kural)
    await db.delete(kural)
    await db.commit()
    # The id came from the URL: no CR/LF into the log line (log injection).
    temiz_id = str(kural_id).replace("\r", "").replace("\n", "")
    logger.info("Öğrenilmiş kural silindi: id=%s user=%s", temiz_id, _user_id(current_user))
    return {"data": {"silindi": True, "id": kural_id}, "error": None}


@router.get("/smmm/onay/queue")
async def get_onay_queue(
    durum:        str = "bekliyor",
    limit:        int = 50,
    offset:       int = 0,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Bekleyen (veya belirli durumdaki) onay kuyruğunu listele.

    Parametreler:
      durum: bekliyor | onaylandi | duzeltildi | reddedildi | all
      limit: sayfa boyutu
      offset: sayfa offseti
    """
    org_id = getattr(current_user, "org_id", None) or getattr(current_user, "organization_id", None)

    query = select(SMMMOnayKaydi).order_by(SMMMOnayKaydi.created_at.desc())

    if durum != "all":
        query = query.where(SMMMOnayKaydi.durum == durum)

    # Without an organisation the filter used to be skipped — every
    # organisation's queue. Such a user sees only what they created.
    if org_id:
        query = query.where(SMMMOnayKaydi.org_id == str(org_id))
    else:
        query = query.where(SMMMOnayKaydi.created_by_user_id == str(current_user.id))

    total_q = select(func.count()).select_from(query.subquery())
    total_res = await db.execute(total_q)
    total = total_res.scalar_one()

    result = await db.execute(query.limit(limit).offset(offset))
    kayitlar = result.scalars().all()

    from app.services.approval_authority import org_has_smmm, verdict

    has_smmm = await org_has_smmm(db, str(org_id) if org_id else None)
    my_role = await acting_role(db, current_user)

    def _verdict_for(k: SMMMOnayKaydi) -> Any:
        return verdict(my_role, (k.orijinal_kayit or {}).get("authority"), has_smmm)

    return {
        "data": {
            "total":   total,
            "limit":   limit,
            "offset":  offset,
            "durum":   durum,
            "kayitlar": [_kayit_to_dict(k, _verdict_for(k)) for k in kayitlar],
        },
        "error": None,
    }


@router.get("/smmm/onay/queue/{job_id}")
async def get_onay_queue_for_job(
    job_id:       str,
    job:          AnalysisJob = Depends(owned_job),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Belirli bir analiz işi için bekleyen onayları listele."""
    result = await db.execute(
        select(SMMMOnayKaydi)
        .where(and_(
            SMMMOnayKaydi.job_id == job_id,
            SMMMOnayKaydi.durum == OnayDurumu.BEKLIYOR,
        ))
        .order_by(SMMMOnayKaydi.tx_amount_kurus.desc().nulls_last())  # Yüksek tutarlı önce
    )
    kayitlar = result.scalars().all()

    return {
        "data": {
            "job_id":    job_id,
            "bekleyen":  len(kayitlar),
            "kayitlar":  [_kayit_to_dict(k) for k in kayitlar],
        },
        "error": None,
    }


@router.post("/smmm/onay/{kayit_id}/onayla")
async def onayla(
    kayit_id:     str,
    req:          OnaylaRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Kaydı onayla — hesap kodu değişmez, sadece onay damgası."""
    kayit = await _entry(db, kayit_id)
    await load_owned_job(db, kayit.job_id, current_user)
    await _decidable(db, kayit, current_user)

    kayit.durum            = OnayDurumu.ONAYLANDI
    kayit.onaylayan_user_id = _user_id(current_user)
    kayit.onay_zamani      = datetime.now(UTC)
    kayit.onay_notu        = req.onay_notu
    kayit.updated_at       = datetime.now(UTC)

    await record_onay(db, current_user, kayit, "approved", reason=req.onay_notu)
    await db.commit()
    logger.info("SMMM onay: kayit=%s user=%s", kayit_id, _user_id(current_user))

    return {"data": _kayit_to_dict(kayit), "error": None}


@router.post("/smmm/onay/{kayit_id}/duzeltle")
async def duzeltle(
    kayit_id:     str,
    req:          DuzelRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Hesap kodunu düzelterek onayla. Orijinal otomatik sınıflandırma korunur."""
    kayit = await _entry(db, kayit_id)
    await load_owned_job(db, kayit.job_id, current_user)
    await _decidable(db, kayit, current_user)

    kayit.durum                  = OnayDurumu.DUZELTILDI
    kayit.onaylayan_user_id      = _user_id(current_user)
    kayit.onay_zamani            = datetime.now(UTC)
    kayit.duzeltilmis_hesap_kodu = req.hesap_kodu
    kayit.duzeltilmis_hesap_adi  = req.hesap_adi
    kayit.duzeltme_aciklama      = req.aciklama
    kayit.updated_at             = datetime.now(UTC)

    # What was corrected is remembered for this organisation (two consistent
    # corrections make a rule; see services/accounting/ogrenilmis_kural). Only this
    # route teaches: a bulk approval is not a judgement on each account.
    if kayit.org_id:
        from app.services.accounting.ogrenilmis_kural import ogren

        await ogren(
            db, str(kayit.org_id), kayit.tx_description,
            (kayit.orijinal_kayit or {}).get("vendor"), req.hesap_kodu, req.hesap_adi,
        )

    await record_onay(db, current_user, kayit, "corrected", reason=req.aciklama)
    await db.commit()
    logger.info(
        "SMMM düzeltme: kayit=%s user=%s yeni_hesap=%s",
        kayit_id, _user_id(current_user), req.hesap_kodu
    )

    return {"data": _kayit_to_dict(kayit), "error": None}


@router.post("/smmm/onay/{kayit_id}/reddet")
async def reddet(
    kayit_id:     str,
    req:          ReddetRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Kaydı reddet. Gerekçe zorunlu."""
    kayit = await _entry(db, kayit_id)
    await load_owned_job(db, kayit.job_id, current_user)
    await _decidable(db, kayit, current_user)

    kayit.durum            = OnayDurumu.REDDEDILDI
    kayit.onaylayan_user_id = _user_id(current_user)
    kayit.onay_zamani      = datetime.now(UTC)
    kayit.onay_notu        = req.neden
    kayit.updated_at       = datetime.now(UTC)

    await record_onay(db, current_user, kayit, "rejected", reason=req.neden)
    await db.commit()
    logger.info("SMMM red: kayit=%s user=%s neden=%s", kayit_id, _user_id(current_user), req.neden)

    return {"data": _kayit_to_dict(kayit), "error": None}


@router.post("/smmm/onay/toplu-onayla")
async def toplu_onayla(
    req:          TopluOnayRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Birden fazla bekleyen kaydı tek seferde onayla (düşük riskli toplu işlem)."""
    if not req.kayit_idler:
        raise HTTPException(status_code=400, detail="En az 1 kayıt ID'si gerekli")
    if len(req.kayit_idler) > 100:
        raise HTTPException(status_code=400, detail="Toplu onay en fazla 100 kayıt destekler")

    result = await db.execute(
        select(SMMMOnayKaydi).where(
            and_(
                SMMMOnayKaydi.id.in_(req.kayit_idler),
                SMMMOnayKaydi.durum == OnayDurumu.BEKLIYOR,
            )
        )
    )
    kayitlar = result.scalars().all()

    # Only entries whose job this user owns; the rest are skipped exactly as
    # an id that does not exist is, so the response says nothing about them.
    job_ids = {k.job_id for k in kayitlar}
    jobs = {
        j.id: j
        for j in (await db.execute(select(AnalysisJob).where(AnalysisJob.id.in_(job_ids)))).scalars()
    } if job_ids else {}
    kayitlar = [
        k for k in kayitlar
        if k.job_id in jobs
        and can_access(current_user, org_id=jobs[k.job_id].org_id, user_id=jobs[k.job_id].user_id)
    ]

    from app.services.approval_authority import check

    allowed = []
    for kayit in kayitlar:
        if (await check(db, current_user, kayit)).allowed:
            allowed.append(kayit)
    yetkisiz = len(kayitlar) - len(allowed)
    kayitlar = allowed

    now = datetime.now(UTC)
    approved_ids = []
    for kayit in kayitlar:
        kayit.durum             = OnayDurumu.ONAYLANDI
        kayit.onaylayan_user_id = _user_id(current_user)
        kayit.onay_zamani       = now
        kayit.onay_notu         = req.onay_notu
        kayit.updated_at        = now
        # Marked so it is not counted as evidence that the classifier is right
        # (guven.gecmisten_olc). Approving a page at once is how a reviewer
        # clears a queue, not a judgement on each account — and counted, it
        # would let bulk approval talk the system into trusting itself.
        kayit.orijinal_kayit = {**(kayit.orijinal_kayit or {}), "karar_turu": "toplu"}
        approved_ids.append(kayit.id)
        await record_onay(db, current_user, kayit, "approved", reason=req.onay_notu, bulk=True)

    await db.commit()
    logger.info("SMMM toplu onay: %d kayit, user=%s", len(approved_ids), _user_id(current_user))

    return {
        "data": {
            "onaylandi_count": len(approved_ids),
            "onaylandi_ids":   approved_ids,
            "requested":       len(req.kayit_idler),
            "skipped":         len(req.kayit_idler) - len(approved_ids),
            # Of the skipped, how many this role may not decide (the policy
            # reserves them for the owner or the accountant).
            "yetkisiz":        yetkisiz,
        },
        "error": None,
    }


@router.get("/smmm/onay/package/{job_id}")
async def get_onay_package(
    job_id:       str,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    SMMM onay paketi özeti: awaiting_review + failed + canonical count.

    Paraşüt → canonical → CFO hattı için muhasebeci paket görünümü.
    """
    from app.models.canonical_transaction import CanonicalTransaction, money_rows

    # The old test skipped itself when the caller had no organisation.
    job = await load_owned_job(db, job_id, current_user)

    bekleyen_q = select(func.count()).where(
        and_(
            SMMMOnayKaydi.job_id == job_id,
            SMMMOnayKaydi.durum == OnayDurumu.BEKLIYOR,
        )
    )
    reddedilen_q = select(func.count()).where(
        and_(
            SMMMOnayKaydi.job_id == job_id,
            SMMMOnayKaydi.durum == OnayDurumu.REDDEDILDI,
        )
    )
    bekleyen = int((await db.execute(bekleyen_q)).scalar_one() or 0)
    reddedilen = int((await db.execute(reddedilen_q)).scalar_one() or 0)

    sync_run_id = None
    meta = job.result_metadata if isinstance(job.result_metadata, dict) else {}
    sync_run_id = meta.get("sync_run_id")

    canonical_count = 0
    try:
        cq = select(func.count()).select_from(CanonicalTransaction).where(
            CanonicalTransaction.org_id == str(job.org_id), money_rows()
        )
        if sync_run_id:
            cq = cq.where(CanonicalTransaction.sync_run_id == str(sync_run_id))
        canonical_count = int((await db.execute(cq)).scalar_one() or 0)
    except Exception as exc:
        # 0 canonical rows in the approval package read as "nothing was booked". Unreadable is said.
        degraded.soft_fail("smmm_onay.canonical_count", exc)
        raise HTTPException(status_code=503, detail="Onay paketi şu an hazırlanamadı; lütfen tekrar deneyin.") from exc

    awaiting_review = bool(job.awaiting_review) or str(job.status) == "awaiting_review"
    failed = str(job.status) == "failed"

    return {
        "data": {
            "job_id": job_id,
            "org_id": str(job.org_id),
            "job_status": str(job.status),
            "awaiting_review": awaiting_review,
            "failed": failed,
            "error_message": job.error_message if failed else None,
            "smmm": {
                "bekliyor": bekleyen,
                "reddedildi": reddedilen,
            },
            "canonical_count": canonical_count,
            "sync_run_id": sync_run_id,
            "quality_score": meta.get("quality_score"),
            "sync_fingerprint": meta.get("sync_fingerprint"),
            "ready_for_export": (
                not failed
                and bekleyen == 0
                and not awaiting_review
                and canonical_count > 0
            ),
        },
        "error": None,
    }


@router.get("/smmm/onay/stats")
async def onay_stats(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Onay kuyruğu istatistikleri."""
    org_id = getattr(current_user, "org_id", None) or getattr(current_user, "organization_id", None)

    counts: dict[str, int] = {}
    for durum in [OnayDurumu.BEKLIYOR, OnayDurumu.ONAYLANDI, OnayDurumu.DUZELTILDI, OnayDurumu.REDDEDILDI]:
        q = select(func.count()).where(SMMMOnayKaydi.durum == durum)
        if org_id:
            q = q.where(SMMMOnayKaydi.org_id == str(org_id))
        else:
            q = q.where(SMMMOnayKaydi.created_by_user_id == str(current_user.id))
        res = await db.execute(q)
        counts[durum] = res.scalar_one()

    # Average confidence of pending items
    avg_conf_q = select(func.avg(SMMMOnayKaydi.otomatik_confidence)).where(
        SMMMOnayKaydi.durum == OnayDurumu.BEKLIYOR
    )
    if org_id:
        avg_conf_q = avg_conf_q.where(SMMMOnayKaydi.org_id == str(org_id))
    else:
        avg_conf_q = avg_conf_q.where(SMMMOnayKaydi.created_by_user_id == str(current_user.id))
    avg_conf_res = await db.execute(avg_conf_q)
    avg_confidence = avg_conf_res.scalar_one()

    return {
        "data": {
            "bekliyor":         counts[OnayDurumu.BEKLIYOR],
            "onaylandi":        counts[OnayDurumu.ONAYLANDI],
            "duzeltildi":       counts[OnayDurumu.DUZELTILDI],
            "reddedildi":       counts[OnayDurumu.REDDEDILDI],
            "toplam":           sum(counts.values()),
            "avg_confidence":   round(float(avg_confidence), 3) if avg_confidence else None,
            "onay_orani":       round(
                (counts[OnayDurumu.ONAYLANDI] + counts[OnayDurumu.DUZELTILDI]) /
                max(1, sum(counts.values()) - counts[OnayDurumu.BEKLIYOR]),
                3
            ),
        },
        "error": None,
    }
