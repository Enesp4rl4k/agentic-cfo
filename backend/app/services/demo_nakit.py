"""Örnek şirketin banka ekstrelerini GERÇEK yükleme yolundan geçirir (golden demo org'u için).

El yazması sonuç yok: dosyalar `ingest.ekle.dosyalari_ekle` (sayfanın ve posta kutusunun kullandığı kapı) ile
alınır, analiz `worker.run_cfo_analysis` ile koşar; satırların bekletilmesi, bakiye kanıtı, defter ve nakit
radarı ne hesaplarsa demo onu gösterir. Eksik olan eksik görünür (bkz. `demo/ornek_sirket/`, üreticisi
`backend/scripts/ornek_ekstre_uret.py`).

Kurgusal şirket: "Örnek Ticaret A.Ş." — ad, IBAN ve karşı taraflar uydurmadır.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.analysis_job import AnalysisJob, JobStatus
from app.services.ingest.job_files import remove_job_files

logger = logging.getLogger(__name__)

# Dosya adları üreticiyle aynı (testler eşitliği kilitler); klon/purge işleri bu adlarla tanır.
NAKIT_DOSYALARI = ("ornek_ticaret_tl_hesap.csv", "ornek_ticaret_usd_hesap.csv")
# parents: [0]=services [1]=app [2]=backend [3]=repo kökü (imajda "/"; operatör `demo/`'yu bağlar — docs/ops/demo-modu.md)
ORNEK_KLASOR = Path(__file__).resolve().parents[3] / "demo" / "ornek_sirket"


# Yenilemede yeni işin işareti: klon bu işleri atlar, takasta (tek kilit altında) işaret kalkar, eskiler silinir.
YENILEME_ISARETI = "yenileme_bekliyor"
TAKAS_KILIDI = "demo-golden-swap"
YENILEME_KILIDI = "demo-golden-refresh"


class NakitYuklemeHatasi(RuntimeError):
    """Örnek ekstre alınamadı ya da analizi tamamlanmadı: golden org eksik kalır, sessizce geçilmez."""


def _isaretli_mi(job: AnalysisJob) -> bool:
    return bool((job.result_metadata or {}).get(YENILEME_ISARETI))


async def _tamam_mi(db: AsyncSession, org_id: str, ad: str) -> bool:
    """Yayımlanmış (takas edilmiş) tamamlanmış iş var mı: işaretli yeni nesil işi "tamam" sayılmaz."""
    isler = (await db.execute(
        select(AnalysisJob).where(
            AnalysisJob.org_id == org_id,
            AnalysisJob.filename == ad,
            AnalysisJob.status == JobStatus.COMPLETED,
        )
    )).scalars().all()
    return any(not _isaretli_mi(j) for j in isler)


async def _yarim_yenilemeyi_kurtar(db: AsyncSession, org_id: str) -> int:
    """Ölen bir yenilemenin kalıntısını temizle: işaretli (takas edilmemiş) işleri, satırlarını ve dosyalarını sil,
    eski nesil satırlarını org'a geri bağla. Yenileme kilidi altında, her yenilemenin başında çağrılır.

    Temizlik yalnız yenileme süreci düşerse atlanır (süreç ölür, `except` çalışmaz); o zaman işaretli işler COMPLETED
    kalır, eski satırlar org'dan ayrık (org_id boş) kalır. Döner: silinen yetim iş sayısı."""
    from sqlalchemy import update

    from app.models.held_transaction import HeldTransaction

    isler = (await db.execute(select(AnalysisJob).where(
        AnalysisJob.org_id == org_id, AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars().all()
    yetim = [str(j.id) for j in isler if _isaretli_mi(j)]
    eski = [str(j.id) for j in isler if not _isaretli_mi(j)]
    if yetim:
        await _isleri_sil(db, org_id, yetim)
        logger.warning("Demo golden: yarım kalmış yenilemenin %d işi silindi (süreç yenileme ortasında ölmüş)", len(yetim))
    if eski:
        await db.execute(update(HeldTransaction).where(
            HeldTransaction.job_id.in_(eski), HeldTransaction.org_id.is_(None)).values(org_id=org_id)
            .execution_options(synchronize_session=False))
        await db.commit()
    return len(yetim)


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


def yenileme_esigi_gun() -> int:
    """Golden'ın son ekstresi bundan eski olursa yenilenir. Radarın bayatlık sınırının (`radar_balance_stale_after_days`)
    ALTINDA tutulur: yenileme, konuğun gördüğü bakiye "bayat" etiketine düşmeden önce koşar. Aynı sabitten türer."""
    return max(1, get_settings().radar_balance_stale_after_days - 3)


async def yenileme_gerekli(db: AsyncSession, org_id: str, bugun: date) -> bool:
    """Ekstrelerden biri eksikse ya da kanıtlı bakiyenin tarihi `yenileme_esigi_gun` günden eskiyse True.

    Bakiye kanıtı yoksa (ekstre var ama zincir doğrulanamadı) da True: sınırı belirleyecek bir tarih yoktur."""
    from app.services.bank_accounts import proven_balances

    for ad in NAKIT_DOSYALARI:
        if not await _tamam_mi(db, org_id, ad):
            return True
    acilis = (await proven_balances(db, org_id)).get("opening")
    if not acilis:
        return True
    return (bugun - date.fromisoformat(str(acilis["date"])[:10])).days > yenileme_esigi_gun()


async def _eski_sorulari_ayir(db: AsyncSession, job_ids: list[str], *, org_id: str | None) -> None:
    """Eski ekstre işlerinin bekleyen satırlarının org bağını ayır (`org_id=None`) ya da geri bağla."""
    from sqlalchemy import update

    from app.models.held_transaction import HeldTransaction

    await db.execute(update(HeldTransaction).where(HeldTransaction.job_id.in_(job_ids)).values(org_id=org_id)
                     .execution_options(synchronize_session=False))
    await db.commit()


async def _isleri_sil(db: AsyncSession, org_id: str, job_ids: list[str]) -> None:
    """Eski ekstre işlerini ve onlara bağlı her satırı (defter dahil) sil. Dosya başka iş paylaşmıyorsa kalkar
    (konuk klonları golden'ın dosyasını paylaşır)."""

    from sqlalchemy import delete, func

    from app.models.anomaly import Anomaly
    from app.models.canonical_transaction import CanonicalTransaction
    from app.models.decision_log import DecisionLog
    from app.models.held_transaction import HeldTransaction
    from app.models.report import Report
    from app.models.transaction import Transaction

    if not job_ids:
        return
    await db.execute(delete(CanonicalTransaction).where(
        CanonicalTransaction.org_id == org_id, CanonicalTransaction.source_job_id.in_(job_ids)))
    for model in (Report, Transaction, Anomaly, DecisionLog, HeldTransaction):
        await db.execute(delete(model).where(model.job_id.in_(job_ids)).execution_options(synchronize_session=False))
    jobs = (await db.execute(select(AnalysisJob).where(AnalysisJob.id.in_(job_ids)))).scalars().all()
    for job in jobs:
        if job.file_path:
            paylasan = (await db.execute(select(func.count()).select_from(AnalysisJob).where(
                AnalysisJob.file_path == job.file_path, AnalysisJob.id.notin_(job_ids)))).scalar_one()
            try:
                if not paylasan:
                    remove_job_files(job.file_path)   # the file and the original beside it
            except OSError:
                logger.warning("Eski örnek ekstre dosyası silinemedi: %s", job.file_path)
        await db.delete(job)
    await db.commit()


async def ekstreleri_yukle(
    db: AsyncSession, org_id: str, klasor: Path | None = None, bitis: date | None = None,
) -> dict[str, Any]:
    """Her örnek ekstreyi ayrı bir iş olarak yükle ve analiz et. Idempotent: taze ve tamamlanmış olan atlanır.

    `bitis` verilirse ekstreler çalışma tarihine göre YERİNDE üretilir (`demo_ornek_ekstre.uret(bitis)`, aynı
    bitiş = aynı bayt); verilmezse `klasor` altındaki sabit dosyalar okunur. `bitis` modunda golden bayatsa
    (`yenileme_gerekli`) yenisi yüklenir ve ESKİSİ yalnızca yenisi tamamen başarılı olunca silinir: yenileme
    düşerse eski golden olduğu gibi kalır, boş org oluşmaz.

    İki dosya BİR istekte verilseydi tek analizde birleşirdi; iki hesap iki iştir (hesap kimliği işten okunur).
    Döviz hesabı TRY P&L'inde gelir üretmez (güven 0.5), güven kapısında bekler: `demo_onayi` kayda geçen
    standart demo onayını verir. Tamamlanmayan iş hata verir, golden eksik kalmış sayılır."""
    from app.services.held_rows import pending_count

    kok = klasor or ORNEK_KLASOR
    icerik: dict[str, str] = {}
    if bitis is not None:
        from app.services.demo_ornek_ekstre import uret

        icerik = uret(bitis)
    bayat = bitis is not None and await yenileme_gerekli(db, org_id, bitis + timedelta(days=1))
    eski = [str(j.id) for j in (await db.execute(select(AnalysisJob).where(
        AnalysisJob.org_id == org_id, AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars().all()
        if not _isaretli_mi(j)] if bayat else []
    if bayat:
        await yukleme_sayacini_sifirla(db, org_id)  # golden'ın sahibi yok; aylık paket sayacı yenilemeyi kesmesin
    if eski:
        # Bekleyen satır kimliği içeriktendir (tarih, tutar, açıklama), iş değil: yenisinin aynı satırı "zaten bekliyor"
        # sayılıp saklanmaz, eskisi silinince soru kaybolurdu. Eski satırlar yenileme süresince org'dan ayrılır (org_id
        # boş), yenisi kendi sorularını tam olarak yazar; düşerse geri bağlanır, başarırsa zaten silinir.
        await _eski_sorulari_ayir(db, eski, org_id=None)
    yeniler: list[str] = []
    ozet: dict[str, Any] = {}
    takas_tamam = False
    try:
        for ad in NAKIT_DOSYALARI:
            if not bayat and await _tamam_mi(db, org_id, ad):
                ozet[ad] = "mevcut"
                continue
            if bitis is not None:
                veri = icerik[ad].encode("utf-8")
            else:
                yol = kok / ad
                if not yol.is_file():
                    raise NakitYuklemeHatasi(f"Örnek ekstre bulunamadı: {yol} (demo/ klasörü imaja bağlı mı?)")
                veri = yol.read_bytes()
            ozet[ad] = await _yukle(db, org_id, ad, veri, yeniler, bekliyor=bool(eski))
        if eski:
            from app.core.distributed_lock import distributed_lock

            # Kilit zaman aşımı da bu bloğun içindedir: kilit alınamazsa eski satırlar org'dan ayrık kalmaz.
            async with distributed_lock(TAKAS_KILIDI, ttl_seconds=120, timeout_seconds=30):   # klon okuması takasın ortasına düşmez
                # Eskiye dokunmadan önce her yeni iş durmalı: başka bir sürecin kurtarması (kilit Redis'siz süreç içine düştüyse
                # ya da yenileme kilidinin TTL'i dolduysa) bu koşunun işlerini silmiş olabilir; eski nesli silip golden'ı boş bırakmayız.
                var = {str(j.id): j for j in (await db.execute(select(AnalysisJob).where(AnalysisJob.id.in_(yeniler))
                       .execution_options(populate_existing=True))).scalars().all()}
                eksik = [jid for jid in yeniler if jid not in var or var[jid].status != JobStatus.COMPLETED
                         or not _isaretli_mi(var[jid])]
                if eksik:
                    logger.warning("Demo golden takası iptal: yeni iş(ler) kayboldu ya da tamam değil (%s); eski nesil korunuyor", eksik)
                    raise NakitYuklemeHatasi(f"Yenileme takası iptal edildi: yeni iş(ler) yok ya da işaretsiz: {eksik}")
                for yj in var.values():
                    yj.result_metadata = {k: v for k, v in (yj.result_metadata or {}).items() if k != YENILEME_ISARETI}
                await db.flush()
                await _isleri_sil(db, org_id, eski)       # tek commit: işaret kalkışı + eskilerin silinişi birlikte
                takas_tamam = True
    except Exception:
        if eski and not takas_tamam:  # yenileme yarıda kaldı: yarım yenileri geri al, eski golden aynen kalsın
            await db.rollback()
            await _isleri_sil(db, org_id, yeniler)
            await _eski_sorulari_ayir(db, eski, org_id=org_id)
        raise
    if eski:
        from app.services.ledger import append_job

        for jid in yeniler:  # eskiyle çakışıp elenen satırlar eskisi silinince deftere girsin (idempotent)
            await append_job(db, jid)
        await db.commit()
        ozet["yenilendi"] = True
    # Yalnızca ekstrelerin soruları: Logo CSV'sinin 163 satırı (para birimi belirsiz) bu sayıya girmez.
    ids = (await db.execute(select(AnalysisJob.id).where(
        AnalysisJob.org_id == org_id, AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars().all()
    ozet["bekleyen_kayit"] = sum([await pending_count(db, org_id, str(i)) for i in ids])
    return ozet


async def _yukle(
    db: AsyncSession, org_id: str, ad: str, veri: bytes, yeniler: list[str], *, bekliyor: bool = False,
) -> str:
    """Tek ekstre: gerçek yükleme kapısı, satır içi analiz, demo onayı. Oluşan iş `yeniler`e hemen yazılır."""
    from app.services.ingest.ekle import EKLENDI, Sahip, dosyalari_ekle
    from app.worker import run_cfo_analysis

    settings = get_settings()
    # Kuyruğa atma: analizi aşağıda satır içi koşuyoruz (Redis/ARQ gerekmez), ikisi yarışmasın.
    onceki = settings.auto_enqueue_analysis_on_upload
    settings.auto_enqueue_analysis_on_upload = False
    try:
        sonuc = await dosyalari_ekle(db, Sahip(org_id, None), [(ad, veri)])
    finally:
        settings.auto_enqueue_analysis_on_upload = onceki
    dosya = sonuc["dosyalar"][0]
    if dosya.get("durum") != EKLENDI or not sonuc.get("job_id"):
        raise NakitYuklemeHatasi(f"{ad} yükleme kapısından geçmedi: {dosya.get('durum')} — {dosya.get('mesaj')}")
    job_id = str(sonuc["job_id"])
    yeniler.append(job_id)
    if bekliyor:
        # İşaret iş PENDING iken yazılır: klon yalnızca COMPLETED işleri alır, yani iş tamamlandığı anda zaten gizlidir
        # (işaret tamamlanmadan SONRA yazılsaydı, arada açılan konuk bir ekstreyi yeni, ötekini eski nesilden alırdı).
        yeni_is = await db.get(AnalysisJob, job_id)
        if yeni_is is None:
            raise NakitYuklemeHatasi(f"{ad} işi yükleme sonrası bulunamadı")
        yeni_is.result_metadata = {**(yeni_is.result_metadata or {}), YENILEME_ISARETI: True}
        await db.commit()
    await run_cfo_analysis({}, job_id, None)
    db.expire_all()   # analiz kendi oturumunda yazdı; `demo_onayi` bayat (işaret yazarken yüklenen) nesneyi okumasın
    await demo_onayi(db, job_id)
    db.expire_all()
    job = await db.get(AnalysisJob, job_id)
    if job is None or job.status != JobStatus.COMPLETED:
        raise NakitYuklemeHatasi(f"{ad} analizi tamamlanmadı (durum: {getattr(job, 'status', None)})")
    if bekliyor and not (job.result_metadata or {}).get(YENILEME_ISARETI):   # analiz işareti silmiş olamaz: sessizce geçme
        raise NakitYuklemeHatasi(f"{ad} işinin yenileme işareti analiz sırasında kayboldu")
    logger.info("Örnek ekstre yüklendi: %s job=%s", ad, job_id)
    return job_id


async def golden_yenile_gerekirse(db: AsyncSession, bugun: date) -> str:
    """Zamanlayıcının çağırdığı yenileme: "yok" (golden yok, hiçbir şey oluşturulmaz) | "taze" | "yenilendi" | "kilitli".

    Ekstreler `bugun - 1 gün` sonlu üretilir. Hata fırlatır (çağıran loglar); düşen yenileme eski golden'ı
    bozmaz, `/demo/guest` onu sunmaya devam eder ve preflight bayatlığı uyarır (`golden_ekstre_durumu`)."""
    from app.models.organization import Organization
    from app.services.demo_template import GOLDEN_SLUG

    golden = (await db.execute(select(Organization).where(Organization.slug == GOLDEN_SLUG))).scalar_one_or_none()
    if golden is None:
        return "yok"
    gid = str(golden.id)
    from app.core.distributed_lock import LockAcquisitionError, distributed_lock

    try:
        # İki zamanlayıcı/worker aynı anda yenilemesin: kilit doluysa bu tur atlanır.
        async with distributed_lock(YENILEME_KILIDI, ttl_seconds=1800, timeout_seconds=0.3):
            await _yarim_yenilemeyi_kurtar(db, gid)   # önceki ölü koşunun kalıntısı "taze" görünmesin
            if not await yenileme_gerekli(db, gid, bugun):
                return "taze"
            await ekstreleri_yukle(db, gid, bitis=bugun - timedelta(days=1))
            return "yenilendi"
    except LockAcquisitionError:
        logger.info("Demo golden yenilemesi başka bir süreçte sürüyor; bu tur atlandı")
        return "kilitli"


async def golden_ekstre_yasi(db: AsyncSession, bugun: date) -> int | None:
    """Golden'ın kanıtlı bakiyesinin (org'un etkin para biriminde) gün olarak yaşı; golden ya da kanıt yoksa None (preflight uyarısı için)."""
    from app.models.organization import Organization
    from app.services.bank_accounts import proven_balances
    from app.services.demo_template import GOLDEN_SLUG

    golden = (await db.execute(select(Organization).where(Organization.slug == GOLDEN_SLUG))).scalar_one_or_none()
    if golden is None:
        return None
    acilis = (await proven_balances(db, str(golden.id))).get("opening")
    if not acilis:
        return None
    return max(0, (bugun - date.fromisoformat(str(acilis["date"])[:10])).days)


async def golden_uyarisi(db: AsyncSession, bugun: date) -> str:
    """Preflight/sağlık satırı: golden hazır mı, ekstreler tam mı, bayatlıyor mu. "WARN" ile başlayan satır uyarıdır."""
    from app.services.demo_template import golden_durumu

    golden = await golden_durumu(db)
    if not golden.nakit_tam:
        return (
            f"WARN  [demo_golden_missing] DEMO_MODE=true but the golden demo org is not ready ({golden.neden}, "
            f"{golden.ekstre_isleri} sample statements): /demo/guest answers 503 or serves no cash radar. "
            "Run `python scripts/demo_prefill.py` (docs/ops/demo-modu.md)."
        )
    yas = await golden_ekstre_yasi(db, bugun)
    limit = get_settings().radar_balance_stale_after_days
    if yas is None or yas > limit:
        return (
            f"WARN  [demo_golden_stale] the golden org's sample statements are {'of unknown age' if yas is None else f'{yas} days old'} "
            f"(radar staleness limit: {limit} days): guests see the balance labelled as last known. The scheduler refreshes it "
            "hourly while DEMO_MODE is on; if this persists, check the worker log or run `python scripts/demo_prefill.py --force`."
        )
    return f"DEMO golden org ready (statements: all, {yas} days old)"
