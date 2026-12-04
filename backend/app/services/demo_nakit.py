"""Örnek şirketin banka ekstrelerini GERÇEK yükleme yolundan geçirir (golden demo org'u için).

El yazması sonuç yok: dosyalar `ingest.ekle.dosyalari_ekle` (sayfanın ve posta kutusunun kullandığı kapı) ile
alınır, analiz `worker.run_cfo_analysis` ile koşar; satırların bekletilmesi, bakiye kanıtı, defter ve nakit
radarı ne hesaplarsa demo onu gösterir. Eksik olan eksik görünür (bkz. `demo/ornek_sirket/`, üreticisi
`backend/scripts/ornek_ekstre_uret.py`).

Kurgusal şirket: "Örnek Ticaret A.Ş." — ad, IBAN ve karşı taraflar uydurmadır.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.analysis_job import AnalysisJob, JobStatus

logger = logging.getLogger(__name__)

# Dosya adları üreticiyle aynı (testler eşitliği kilitler); klon/purge işleri bu adlarla tanır.
NAKIT_DOSYALARI = ("ornek_ticaret_tl_hesap.csv", "ornek_ticaret_usd_hesap.csv")
# parents: [0]=services [1]=app [2]=backend [3]=repo kökü (imajda "/"; operatör `demo/`'yu bağlar — docs/ops/demo-modu.md)
ORNEK_KLASOR = Path(__file__).resolve().parents[3] / "demo" / "ornek_sirket"


class NakitYuklemeHatasi(RuntimeError):
    """Örnek ekstre alınamadı ya da analizi tamamlanmadı: golden org eksik kalır, sessizce geçilmez."""


async def _tamam_mi(db: AsyncSession, org_id: str, ad: str) -> bool:
    return (
        await db.execute(
            select(AnalysisJob.id).where(
                AnalysisJob.org_id == org_id,
                AnalysisJob.filename == ad,
                AnalysisJob.status == JobStatus.COMPLETED,
            ).limit(1)
        )
    ).scalar_one_or_none() is not None


async def demo_onayi(db: AsyncSession, job_id: str) -> bool:
    """Golden demo analizi için kalıcı onay (api/analysis.py'nin aynası); `demo_prefill` de bunu kullanır.

    Güven kapısı koşuyu tutabilir (AWAITING_REVIEW): demo org'unun başında kimse yoktur, bu yüzden onay kayda
    geçerek verilir (`approved_by: demo-prefill`) ve tutulan devam (şirket bağlamı, defter, zincir) bir kez koşar.
    Bu yalnızca analizin güven kapısıdır: tutulan SATIRLARA (HeldTransaction) dokunmaz, onlar bir kişiyi bekler."""
    from sqlalchemy import update

    from app.services.review_continuation import devam_et

    job = await db.get(AnalysisJob, job_id)
    if job is None or not job.awaiting_review:
        return False

    now = datetime.now(UTC)
    meta = dict(job.result_metadata or {})
    meta["review"] = {"approved_by": "demo-prefill", "approved_at": now.isoformat(), "devam": "bekliyor"}
    res = await db.execute(
        update(AnalysisJob)
        .where(AnalysisJob.id == job_id, AnalysisJob.awaiting_review.is_(True))
        .values(awaiting_review=False, status=JobStatus.COMPLETED, updated_at=now, result_metadata=meta)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if res.rowcount != 1:  # type: ignore[attr-defined]
        return False
    logger.info("Job %s held for review — approved, running continuation", job_id)
    logger.info("Continuation: %s", await devam_et(job_id))
    return True


async def yukleme_sayacini_sifirla(db: AsyncSession, org_id: str) -> None:
    """Golden org'un aylık yükleme sayacını sıfırla (yalnızca `demo_prefill --force`, purge'ün ardından).

    Yükleme kapısı paket limitini uygular (ücretsiz plan: ayda 3); golden'ın sahibi yoktur ve saydığı dosyalar
    purge ile silinmiştir. Sayaç sıfırlanmazsa aynı ay içinde ikinci yenileme "Paket limitiniz doldu" ile düşer."""
    from sqlalchemy import text

    await db.execute(text("DELETE FROM usage_events WHERE org_id = :o AND resource = 'upload'"), {"o": org_id})
    await db.commit()


async def ekstreleri_yukle(db: AsyncSession, org_id: str, klasor: Path | None = None) -> dict[str, Any]:
    """Her örnek ekstreyi ayrı bir iş olarak yükle ve analiz et. Idempotent: tamamlanmış olan atlanır.

    İki dosya BİR istekte verilseydi tek analizde birleşirdi; iki hesap iki iştir (hesap kimliği işten okunur).
    Döviz hesabı TRY P&L'inde gelir üretmez (güven 0.5), güven kapısında bekler: `demo_onayi` kayda geçen
    standart demo onayını verir. Tamamlanmayan iş hata verir, golden eksik kalmış sayılır."""
    from app.services.held_rows import pending_count
    from app.services.ingest.ekle import EKLENDI, Sahip, dosyalari_ekle
    from app.worker import run_cfo_analysis

    kok = klasor or ORNEK_KLASOR
    settings = get_settings()
    ozet: dict[str, Any] = {}
    for ad in NAKIT_DOSYALARI:
        if await _tamam_mi(db, org_id, ad):
            ozet[ad] = "mevcut"
            continue
        yol = kok / ad
        if not yol.is_file():
            raise NakitYuklemeHatasi(f"Örnek ekstre bulunamadı: {yol} (demo/ klasörü imaja bağlı mı?)")
        # Kuyruğa atma: analizi aşağıda satır içi koşuyoruz (Redis/ARQ gerekmez), ikisi yarışmasın.
        onceki = settings.auto_enqueue_analysis_on_upload
        settings.auto_enqueue_analysis_on_upload = False
        try:
            sonuc = await dosyalari_ekle(db, Sahip(org_id, None), [(ad, yol.read_bytes())])
        finally:
            settings.auto_enqueue_analysis_on_upload = onceki
        dosya = sonuc["dosyalar"][0]
        if dosya.get("durum") != EKLENDI or not sonuc.get("job_id"):
            raise NakitYuklemeHatasi(f"{ad} yükleme kapısından geçmedi: {dosya.get('durum')} — {dosya.get('mesaj')}")
        job_id = str(sonuc["job_id"])
        await run_cfo_analysis({}, job_id, None)
        await demo_onayi(db, job_id)
        db.expire_all()
        job = await db.get(AnalysisJob, job_id)
        if job is None or job.status != JobStatus.COMPLETED:
            raise NakitYuklemeHatasi(f"{ad} analizi tamamlanmadı (durum: {getattr(job, 'status', None)})")
        ozet[ad] = job_id
        logger.info("Örnek ekstre yüklendi: %s job=%s", ad, job_id)
    # Yalnızca ekstrelerin soruları: Logo CSV'sinin 163 satırı (para birimi belirsiz) bu sayıya girmez.
    ids = (await db.execute(select(AnalysisJob.id).where(
        AnalysisJob.org_id == org_id, AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars().all()
    ozet["bekleyen_kayit"] = sum([await pending_count(db, org_id, str(i)) for i in ids])
    return ozet
