"""
Anomalies API — GET /anomalies/{job_id}, POST /anomalies/scan/{job_id},
                GET /anomalies/explain/{anomaly_id}

Kullanıcı muhasebe verisini yükleyip analiz ettikten sonra
bu endpoint'ler anomali sonuçlarını döner ve manuel tarama başlatır.
"""
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.access import load_owned_job, require_writer
from app.api.auth import get_current_user
from app.core.currency_totals import fmt_amount
from app.database import get_db
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.anomaly import Anomaly
from app.models.transaction import Transaction
from app.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter()


def _check_job_access(job: AnalysisJob, user: User) -> None:
    if user.org_id and job.org_id and job.org_id != user.org_id:
        raise HTTPException(status_code=403, detail="Bu kayda erişim yetkiniz yok.")


# ── Response helpers ──────────────────────────────────────────────────────────

def _anomaly_dict(a: Anomaly) -> dict:
    return {
        "id": a.id,
        "job_id": a.job_id,
        "anomaly_type": a.anomaly_type,
        "severity": a.severity,
        "title": a.title,
        "description": a.description,
        "transaction_ids": a.transaction_ids,
        "evidence": a.evidence,
        "confidence": float(a.confidence) if a.confidence else None,
        "acknowledged": a.acknowledged,
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "created_at": a.created_at.isoformat(),
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/anomalies/{job_id}")
async def list_anomalies(
    job_id: str,
    severity: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all anomalies for a completed analysis job."""
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)

    stmt = select(Anomaly).where(Anomaly.job_id == job_id)
    if severity:
        stmt = stmt.where(Anomaly.severity == severity)
    stmt = stmt.order_by(
        Anomaly.severity,  # critical first (alphabetical happens to be wrong order)
        Anomaly.created_at.desc(),
    )

    result = await db.execute(stmt)
    anomalies = result.scalars().all()

    # severity ordering for proper sort
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    sorted_anomalies = sorted(anomalies, key=lambda a: sev_order.get(a.severity, 4))

    return {
        "data": {
            "job_id": job_id,
            "total": len(sorted_anomalies),
            "critical": sum(1 for a in sorted_anomalies if a.severity == "critical"),
            "high": sum(1 for a in sorted_anomalies if a.severity == "high"),
            "medium": sum(1 for a in sorted_anomalies if a.severity == "medium"),
            "low": sum(1 for a in sorted_anomalies if a.severity == "low"),
            "anomalies": [_anomaly_dict(a) for a in sorted_anomalies],
        },
        "error": None,
    }


@router.post("/anomalies/scan/{job_id}",
    dependencies=[Depends(require_writer)])
async def scan_anomalies(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Trigger anomaly detection on an already-completed job's transactions.
    Useful for re-scanning after category corrections.
    """
    job = await db.get(AnalysisJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Analiz bulunamadı.")
    _check_job_access(job, current_user)
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=409,
            detail="Anormallik taraması için analizin tamamlanmış olması gerekir; bu analiz henüz tamamlanmadı.",
        )

    # Load transactions
    result = await db.execute(
        select(Transaction).where(Transaction.job_id == job_id)
    )
    txs = result.scalars().all()
    if not txs:
        raise HTTPException(status_code=404, detail="Bu analiz için işlem bulunamadı.")

    # Convert to dicts for the agent
    tx_dicts = [
        {
            "id": tx.id,
            "amount_cents": tx.amount_kurus,
            "currency": tx.currency,
            "type": tx.type,
            "category": tx.category,
            "description": tx.description,
            "vendor": tx.vendor,
            "transaction_date": tx.transaction_date.isoformat() if tx.transaction_date else None,
            "confidence": float(tx.confidence) if tx.confidence is not None else None,
        }
        for tx in txs
    ]

    # Load existing dashboard for cashflow data
    from sqlalchemy import select as sa_select

    from app.models.report import Report, ReportFormat
    report_result = await db.execute(
        sa_select(Report).where(
            Report.job_id == job_id,
            Report.report_format == ReportFormat.JSON,
        )
    )
    report = report_result.scalars().first()
    cashflow = {}
    if report and report.data:
        cashflow = report.data.get("cashflow", {})

    # Run anomaly detection
    from app.agents.anomaly_agent import (
        _generate_anomaly_narrative,
        detect_duplicates,
        detect_expense_spikes,
        detect_negative_cashflow_streak,
        detect_round_numbers,
        detect_unusual_amounts,
        detect_vendor_concentration,
    )

    all_anomalies = []
    all_anomalies.extend(detect_duplicates(tx_dicts))
    all_anomalies.extend(detect_unusual_amounts(tx_dicts))
    all_anomalies.extend(detect_vendor_concentration(tx_dicts))
    all_anomalies.extend(detect_expense_spikes(tx_dicts))
    all_anomalies.extend(detect_round_numbers(tx_dicts))
    if cashflow:
        all_anomalies.extend(detect_negative_cashflow_streak(cashflow))

    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    all_anomalies.sort(key=lambda a: sev_order.get(a["severity"], 4))

    # Delete existing anomalies for this job and re-insert
    existing = await db.execute(select(Anomaly).where(Anomaly.job_id == job_id))
    for old in existing.scalars().all():
        await db.delete(old)

    new_rows = []
    for a in all_anomalies:
        row = Anomaly(
            job_id=job_id,
            anomaly_type=a["anomaly_type"],
            severity=a["severity"],
            title=a["title"],
            description=a["description"],
            transaction_ids=a.get("transaction_ids"),
            evidence=a.get("evidence"),
            confidence=a.get("confidence"),
        )
        db.add(row)
        new_rows.append(row)

    await db.commit()

    if job.org_id:
        # P4: anomaly.detected — non-fatal, a trigger never fails the rescan.
        try:
            from app.services.triggers.sources import emit_anomaly_detected

            await emit_anomaly_detected(db, job_id=job_id, org_id=str(job.org_id))
        except Exception as exc:
            await db.rollback()
            logger.warning("anomaly trigger failed job=%s (non-fatal): %s", job_id, exc)

    narrative = await _generate_anomaly_narrative(all_anomalies, None)

    return {
        "data": {
            "job_id": job_id,
            "scanned": len(tx_dicts),
            "anomalies_found": len(all_anomalies),
            "critical": sum(1 for a in all_anomalies if a["severity"] == "critical"),
            "high": sum(1 for a in all_anomalies if a["severity"] == "high"),
            "narrative": narrative,
        },
        "error": None,
    }


class AcknowledgeRequest(BaseModel):
    acknowledged: bool = True


@router.patch("/anomalies/{anomaly_id}/acknowledge",
    dependencies=[Depends(require_writer)])
async def acknowledge_anomaly(
    anomaly_id: str,
    body: AcknowledgeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Mark an anomaly as acknowledged (dismissed by the CFO)."""
    anomaly = await db.get(Anomaly, anomaly_id)
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anormallik kaydı bulunamadı.")
    # Dismissing an alert is a write; it took no user, so anyone could
    # silence any organisation's anomalies.
    await load_owned_job(db, anomaly.job_id, current_user)

    anomaly.acknowledged = body.acknowledged
    anomaly.acknowledged_at = datetime.now(UTC) if body.acknowledged else None
    await db.commit()

    return {"data": _anomaly_dict(anomaly), "error": None}


# ── GET /anomalies/explain/{anomaly_id} — Streaming RCA ──────────────────────

@router.get("/anomalies/explain/{anomaly_id}", response_model=None)
async def explain_anomaly(
    anomaly_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """
    Streaming Root Cause Analysis (RCA) for a single anomaly.

    Returns SSE stream of text tokens explaining:
    1. Root cause (why this is anomalous)
    2. Contributing transactions
    3. Recommended corrective action

    Frontend should listen on EventSource and accumulate tokens.
    Final event: data: [DONE]
    """
    anomaly = await db.get(Anomaly, anomaly_id)
    if anomaly is not None:
        try:
            await load_owned_job(db, anomaly.job_id, current_user)
        except HTTPException:
            anomaly = None      # someone else's: answered exactly like a missing one
    if not anomaly:
        async def _not_found():
            yield "data: Anomali bulunamadı.\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(_not_found(), media_type="text/event-stream")

    # Load related transactions for context
    tx_ids = anomaly.transaction_ids or []
    related_txs: list[dict[str, Any]] = []
    if tx_ids:
        tx_result = await db.execute(
            select(Transaction).where(Transaction.id.in_(tx_ids[:10]))
        )
        for tx in tx_result.scalars().all():
            related_txs.append({
                "id": str(tx.id),
                "amount": tx.amount_kurus / 100 if tx.amount_kurus else 0,
                "currency": tx.currency,
                "vendor": tx.vendor or "",
                "category": tx.category or "",
                "description": tx.description or "",
                "date": tx.transaction_date.isoformat() if tx.transaction_date else "",
            })

    evidence = anomaly.evidence or {}
    evidence_text = ", ".join(f"{k}: {v}" for k, v in evidence.items() if k not in ("detectors",))
    tx_text = "\n".join(
        f"  - {t['date']} | {t['vendor']} | {t['category']} | {fmt_amount(t['amount'], t['currency'], 2)} | {t['description']}"
        for t in related_txs
    ) or "  (ilgili işlem bulunamadı)"


    async def _generate():
        try:
            from app.platform.model_gateway import LLMBudgetExceeded, LLMDisabled, LLMEgressRefused
            from app.platform.model_gateway import stream as _gw_stream

            prompt = (
                f"Anomali Başlığı: {anomaly.title}\n"
                f"Açıklama: {anomaly.description}\n"
                f"Tür: {anomaly.anomaly_type} | Önem: {anomaly.severity}\n"
                f"Kanıt: {evidence_text}\n"
                f"İlgili İşlemler:\n{tx_text}\n\n"
                "Türkçe olarak şu 3 başlıkla açıkla:\n"
                "1. 🔍 KÖK NEDEN: Bu neden anomali?\n"
                "2. 📊 ETKİ ANALİZİ: Finansal etkisi nedir?\n"
                "3. ✅ ÖNERİLEN ADIM: CFO ne yapmalı?\n"
                "Her bölüm 2-3 cümle olsun, somut rakam kullan."
            )

            async for token in _gw_stream(
                task="quick_analysis",
                system_prompt="Sen bir kıdemli CFO danışmanısın. Verilen anomali için kısa, net ve eyleme geçirilebilir bir kök neden analizi yap.",
                prompt=prompt,
                max_tokens=500,
            ):
                if token:
                    yield f"data: {token}\n\n"

        except LLMEgressRefused as refused:  # masked mode failed closed: nothing was sent
            yield f"data: {refused} Bu açıklama üretilmedi.\n\n"
        except LLMBudgetExceeded as budget_stop:  # the quota, not an error: say it in plain words
            yield f"data: Yapay zekâ adımı atlandı ({budget_stop.reason_tr}): bu açıklama üretilmedi.\n\n"
        except LLMDisabled:
            yield "data: Yapay zekâ adımı kapalı (LLM_DATA_MODE=off): bu açıklama üretilmedi.\n\n"
        except Exception:
            logger.exception("Anomaly narrative stream failed")
            yield "data: Analiz başlatılamadı. Biraz sonra tekrar deneyin (hata kodu: anomali_anlatisi_basarisiz).\n\n"
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
