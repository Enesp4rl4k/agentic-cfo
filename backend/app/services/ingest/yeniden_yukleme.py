"""The same PDF uploaded twice: said at once (prova 8, finding 7).

A CSV or Excel statement is previewed, and the preview says how many of its rows are already in the books. A PDF has no
preview (the statement is read when the analysis runs), so a second upload of the same file passed in silence and its result
card spoke of "kararınızı bekleyen" rows that sit in the first upload. The file's SHA-256 is kept on the job
(`result_metadata["upload_sha256"]`); an upload whose bytes match an earlier job of the same company is named as a repeat of it.
Nothing is blocked or removed: it is a fact the person is told, and the ledger's own rules keep the same rows from counting twice.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob

KEY = "upload_sha256"
LOOKBACK = 500


async def earlier_upload(db: AsyncSession, org_id: str, sha: str) -> dict[str, Any] | None:
    """{"job_id", "dosya", "tarih"} of the company's latest earlier job made from the same bytes, or None."""
    rows = (await db.execute(
        select(AnalysisJob.id, AnalysisJob.filename, AnalysisJob.created_at, AnalysisJob.result_metadata)
        .where(AnalysisJob.org_id == org_id).order_by(desc(AnalysisJob.created_at)).limit(LOOKBACK)
    )).all()
    for job_id, filename, created, meta in rows:
        if (meta or {}).get(KEY) == sha:
            return {"job_id": job_id, "dosya": filename, "tarih": created.date().isoformat() if created else None}
    return None


def sentence(earlier: dict[str, Any]) -> str:
    when = f", {earlier['tarih'][8:10]}.{earlier['tarih'][5:7]}.{earlier['tarih'][:4]}" if earlier.get("tarih") else ""
    return (
        f"Bu dosya daha önce yüklenmişti ({earlier['dosya']}{when}); aynı satırlar toplamlara ikinci kez girmez, "
        "bu yükleme yeni satır eklemiyorsa sonuç kartı bunu söyler."
    )
