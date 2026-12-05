"""
Golden demo şablonundan konuk org klonlama (DEMO_PLAN §D2).

`scripts/demo_prefill.py` bir kez "golden" org'u (slug=demo-golden) doldurur;
her yeni konuk org (/demo/guest) bu golden'dan kopya alır: AnalysisJob +
Report + Transaction + Anomaly + CompanyContext + semantic snapshot.

Job id yeniden üretilir ve JSON gövdelerindeki eski referanslar patch'lenir
(analiz job id + context_json içindeki org_id) — her konuk KENDİ satırlarına
sahip olur: tenant izolasyonu korunur, /dashboard/{job} sahiplik denetimi ile
/context/me aynı anda doğru org'u görür.

Örnek şirketin banka ekstresi işleri de (`demo_nakit.NAKIT_DOSYALARI`) aynı yoldan klonlanır: iş + işlemler +
bekleyen satırlar (HeldTransaction) + defter. Nakit radarı bu satırlardan canlı hesaplanır; klon kendi
sayısını üretmez, golden'ın aldığı yükleme sonucunu taşır.

Golden yoksa ya da boşsa `golden_durumu` bunu söyler; `/demo/guest` o zaman konuğa BOŞ org vermez, hata döner.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.anomaly import Anomaly
from app.models.canonical_transaction import CanonicalTransaction
from app.models.category_override import CategoryOverride
from app.models.company_context import CompanyContextSnapshot
from app.models.company_semantic_snapshot import CompanySemanticSnapshotRow
from app.models.decision_log import DecisionLog
from app.models.held_transaction import HeldTransaction
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.organization import Organization
from app.models.report import Report
from app.models.transaction import Transaction
from app.services.demo_nakit import NAKIT_DOSYALARI, YENILEME_ISARETI
from app.services.held_rows import row_key
from app.services.ingest.job_files import remove_job_files
from app.services.ledger import append_job

logger = logging.getLogger(__name__)

GOLDEN_SLUG = "demo-golden"
DEMO_FILENAME = "logo_tiger_2024_demo.csv"

# D4 konuk parmak izi — /demo/guest bu ikisini birlikte yazar; bir kullanıcının
# kendi org'u (demo-<hex> slug seçse bile) bu description'ı taşımaz, TTL cron'u
# böylece gerçek org'ın workspace'ine asla dokunmaz.
GUEST_SLUG_RE = re.compile(r"^demo-[0-9a-f]{12}$")
GUEST_DESCRIPTION = "Otomatik oluşturulmuş misafir demo çalışma alanı."


def is_guest_org(org: Organization) -> bool:
    """True only for orgs minted by POST /demo/guest: the server-set flag, plus the slug/description it wrote.

    The flag alone decides; the slug and description are kept as a consistency check. A user-chosen slug
    or description never makes an organisation a guest workspace."""
    return (
        bool(org.is_demo_guest)
        and bool(GUEST_SLUG_RE.match(org.slug or ""))
        and org.description == GUEST_DESCRIPTION
    )


@dataclass
class CloneOutcome:
    cloned: bool
    reason: str  # ok | no_golden | no_golden_job | already_cloned
    job_id: str | None = None
    counts: dict[str, int] = field(default_factory=dict)


@dataclass
class GoldenDurumu:
    hazir: bool           # konuğa verilecek bir şey var (golden org + tamamlanmış demo analizi)
    neden: str            # ok | no_golden | no_golden_job
    ekstre_isleri: int = 0   # golden'daki tamamlanmış örnek ekstre sayısı (NAKIT_DOSYALARI içinden)

    @property
    def nakit_tam(self) -> bool:
        return self.hazir and self.ekstre_isleri == len(NAKIT_DOSYALARI)


async def golden_durumu(db: AsyncSession) -> GoldenDurumu:
    """Golden org var mı ve içinde tamamlanmış analiz var mı — `/demo/guest` ve preflight'ın tek kaynağı."""
    golden = (
        await db.execute(select(Organization).where(Organization.slug == GOLDEN_SLUG))
    ).scalar_one_or_none()
    if golden is None:
        return GoldenDurumu(False, "no_golden")
    done = (
        await db.execute(
            select(AnalysisJob.filename, AnalysisJob.result_metadata).where(
                AnalysisJob.org_id == str(golden.id),
                AnalysisJob.status == JobStatus.COMPLETED,
                AnalysisJob.filename.in_((DEMO_FILENAME, *NAKIT_DOSYALARI)),
            )
        )
    ).all()
    done = [ad for ad, meta in done if not (meta or {}).get(YENILEME_ISARETI)]   # takas edilmemiş yeni nesil sayılmaz
    if DEMO_FILENAME not in done:
        return GoldenDurumu(False, "no_golden_job", len(set(done) & set(NAKIT_DOSYALARI)))
    return GoldenDurumu(True, "ok", len(set(done) & set(NAKIT_DOSYALARI)))


def _patch_str(text: str | None, pairs: list[tuple[str, str]]) -> str | None:
    """Replace id references inside a JSON string column."""
    if text is None:
        return None
    for old, new in pairs:
        text = text.replace(old, new)
    return text


def _patch_value(value: Any, pairs: list[tuple[str, str]]) -> Any:
    """Replace id references inside a JSON-serializable structure (Report.data)."""
    if value is None:
        return None
    text = json.dumps(value, ensure_ascii=False)
    for old, new in pairs:
        text = text.replace(old, new)
    return json.loads(text)


def _copy_row(model: Any, source: Any, **overrides: Any) -> Any:
    """New row of `model` with every column copied except `id` + overrides."""
    names = {c.name for c in type(source).__table__.columns}
    data = {
        name: getattr(source, name)
        for name in names
        if name != "id" and name not in overrides
    }
    return model(**data, **overrides)


async def _clone_children(
    db: AsyncSession, old_job_id: str, new_job_id: str, target_org_id: str,
    pairs: list[tuple[str, str]], counts: dict[str, int], *, with_held: bool,
) -> None:
    """Job-scoped rows the dashboard, the ledger and the pending-items screen read, re-homed to the new job.

    `with_held`: örnek ekstrelerin bekleyen satırları konuğa taşınır (nakit demosunun soruları bunlardır). Logo
    CSV'sinin satırları golden'da para birimi belirsiz olduğu için hep bekler (163 satır); onlar eskiden de
    klonlanmazdı ve ekranı aynı soruyla doldurmasınlar diye öyle kalır."""
    reports = (await db.execute(select(Report).where(Report.job_id == old_job_id))).scalars().all()
    for report_row in reports:
        db.add(
            _copy_row(
                Report, report_row, id=str(uuid.uuid4()), job_id=new_job_id,
                data=_patch_value(report_row.data, pairs),
            )
        )
    txs = (await db.execute(select(Transaction).where(Transaction.job_id == old_job_id))).scalars().all()
    for tx_row in txs:
        db.add(_copy_row(Transaction, tx_row, id=str(uuid.uuid4()), job_id=new_job_id))
    anomalies = (await db.execute(select(Anomaly).where(Anomaly.job_id == old_job_id))).scalars().all()
    for anomaly_row in anomalies:
        db.add(_copy_row(Anomaly, anomaly_row, id=str(uuid.uuid4()), job_id=new_job_id))
    # Bekleyen satırlar: soru olduğu gibi (payload + gerekçe kodları) konuğun org'una taşınır. `row_key` org'u
    # içerir; yeniden hesaplanır, aynı dosya yeniden yüklenirse aynı soru bir kez sorulur (register_held ile aynı sayım).
    held = (
        await db.execute(
            select(HeldTransaction).where(HeldTransaction.job_id == old_job_id).order_by(HeldTransaction.created_at)
        )
    ).scalars().all() if with_held else []
    seen: Counter[str] = Counter()
    for held_row in held:
        base = row_key(target_org_id, held_row.payload, 1)
        seen[base] += 1
        db.add(
            _copy_row(
                HeldTransaction, held_row, id=str(uuid.uuid4()), job_id=new_job_id, org_id=target_org_id,
                row_key=row_key(target_org_id, held_row.payload, seen[base]),
            )
        )
    for key, n in (("reports", len(reports)), ("transactions", len(txs)), ("anomalies", len(anomalies)), ("held", len(held))):
        counts[key] = counts.get(key, 0) + n


async def clone_demo_workspace(db: AsyncSession, target_org_id: str) -> CloneOutcome:
    """Clone the golden demo workspace into `target_org_id`. Idempotent."""
    golden = (
        await db.execute(
            select(Organization).where(Organization.slug == GOLDEN_SLUG)
        )
    ).scalar_one_or_none()
    if golden is None:
        return CloneOutcome(cloned=False, reason="no_golden")
    golden_org_id = str(golden.id)

    # Idempotency: the target already carries a demo job (seeded or cloned).
    existing = (
        await db.execute(
            select(AnalysisJob.id)
            .where(
                AnalysisJob.org_id == target_org_id,
                AnalysisJob.filename == DEMO_FILENAME,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return CloneOutcome(
            cloned=False, reason="already_cloned", job_id=str(existing)
        )

    # The golden's latest completed demo analysis — the template to copy.
    job = (
        await db.execute(
            select(AnalysisJob)
            .where(
                AnalysisJob.org_id == golden_org_id,
                AnalysisJob.filename == DEMO_FILENAME,
                AnalysisJob.status == JobStatus.COMPLETED,
            )
            .order_by(desc(AnalysisJob.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if job is None:
        return CloneOutcome(cloned=False, reason="no_golden_job")

    old_job_id = str(job.id)
    new_job_id = str(uuid.uuid4())
    # Örnek ekstre işleri: her dosyanın en yeni tamamlanmış işi, eskiden yeniye (golden'ın yükleme sırası).
    statements = list(
        (
            await db.execute(
                select(AnalysisJob)
                .where(
                    AnalysisJob.org_id == golden_org_id,
                    AnalysisJob.filename.in_(NAKIT_DOSYALARI),
                    AnalysisJob.status == JobStatus.COMPLETED,
                )
                .order_by(AnalysisJob.created_at)
            )
        ).scalars().all()
    )
    # Yenilemenin henüz takas edilmemiş yeni işleri atlanır: iki ekstre de aynı nesilden gelir.
    statements = [j for j in statements if not (j.result_metadata or {}).get(YENILEME_ISARETI)]
    statements = list({j.filename: j for j in statements}.values())
    stmt_ids = {str(j.id): str(uuid.uuid4()) for j in statements}
    pairs: list[tuple[str, str]] = [
        (old_job_id, new_job_id),
        *stmt_ids.items(),
        (golden_org_id, target_org_id),
    ]
    counts: dict[str, int] = {}
    now = datetime.now(UTC)

    # AnalysisJob: created_at must read "now" — /demo/seed idempotency and
    # /demo/status key off recency; a clone looks freshly seeded. Status,
    # filename, file_path, result_metadata copy unchanged. Ekstre işleri demo
    # analizinden hemen ÖNCE oluşmuş görünür (golden'daki sıra: ekstreler, sonra Logo).
    for offset, stmt in enumerate(reversed(statements), start=1):
        db.add(
            _copy_row(
                AnalysisJob,
                stmt,
                id=stmt_ids[str(stmt.id)],
                org_id=target_org_id,
                user_id=None,
                created_at=now - timedelta(minutes=offset),
                result_metadata=_patch_value(stmt.result_metadata, pairs),
            )
        )
    db.add(
        _copy_row(
            AnalysisJob,
            job,
            id=new_job_id,
            org_id=target_org_id,
            user_id=None,
            created_at=now,
        )
    )
    counts["statement_jobs"] = len(statements)

    await _clone_children(db, old_job_id, new_job_id, target_org_id, pairs, counts, with_held=False)
    for old_id, new_id in stmt_ids.items():
        await _clone_children(db, old_id, new_id, target_org_id, pairs, counts, with_held=True)

    # CompanyContext: one row per org; context_json embeds org_id and the
    # active_cfo_job_id / last_cfo_result.job_id references — all patched.
    ctx_row = (
        await db.execute(
            select(CompanyContextSnapshot).where(
                CompanyContextSnapshot.org_id == golden_org_id
            )
        )
    ).scalar_one_or_none()
    if ctx_row is not None:
        db.add(
            _copy_row(
                CompanyContextSnapshot,
                ctx_row,
                id=str(uuid.uuid4()),
                org_id=target_org_id,
                context_json=_patch_str(ctx_row.context_json, pairs),
            )
        )
        counts["context"] = 1

    # Semantic snapshot: latest period for the golden org, ids patched.
    snap = (
        await db.execute(
            select(CompanySemanticSnapshotRow)
            .where(CompanySemanticSnapshotRow.org_id == golden_org_id)
            .order_by(desc(CompanySemanticSnapshotRow.updated_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if snap is not None:
        db.add(
            _copy_row(
                CompanySemanticSnapshotRow,
                snap,
                id=str(uuid.uuid4()),
                org_id=target_org_id,
                metrics_json=_patch_str(snap.metrics_json, pairs),
                drivers_json=_patch_str(snap.drivers_json, pairs),
                evidence_json=_patch_str(snap.evidence_json, pairs),
                brief_json=_patch_str(snap.brief_json, pairs),
                source_job_ids=_patch_str(snap.source_job_ids, pairs),
            )
        )
        counts["semantic"] = 1

    await db.commit()
    logger.info(
        "Demo workspace cloned: golden job %s → org %s job %s (%s)",
        old_job_id[:8],
        target_org_id[:8],
        new_job_id[:8],
        counts,
    )
    await db.flush()
    # Defter: ekstreler önce, demo analizi sonra (golden'daki sıra); radar bu satırlardan hesaplanır.
    counts["ledger"] = sum(
        [(await append_job(db, jid))["new"] for jid in [*stmt_ids.values(), new_job_id]]
    )
    return CloneOutcome(cloned=True, reason="ok", job_id=new_job_id, counts=counts)


async def purge_demo_workspace(db: AsyncSession, org_id: str) -> dict[str, int]:
    """
    Konuk demo workspace'ini sil — `clone_demo_workspace`'ın tersi (DEMO_PLAN §D4).

    `DELETE /demo/reset` ile TTL cron'unun (`_demo_guest_ttl_purge`) ortak
    çekirdeği. Silinenler: org'un tüm job'ları (konuğun yüklediği dosyalar dahil) ve onlara sert FK ile
    bağlı satırlar (Report / Transaction / Anomaly / DecisionLog / HeldTransaction), org'un
    CompanyContextSnapshot'ı (Redis cache dahil) ve CompanySemanticSnapshotRow.

    Dosya yalnızca başka hiçbir job'la paylaşılmıyorsa disetten kalkar — clone
    dosyayı golden'dan kopyalamaz, paylaşır; golden'in dosyası asla silinmez.

    Idempotent: temizlenecek şey yoksa sıfır sayaçlarla döner.
    """
    from app.services.company_context import invalidate_company_context

    # Sabit yanıt şekli: idempotent ikinci çağrıda da tüm sayaçlar görünür.
    counts: dict[str, int] = {
        "jobs": 0,
        "reports": 0,
        "transactions": 0,
        "anomalies": 0,
        "decision_logs": 0,
        "held": 0,
        "semantic": 0,
        "context": 0,
    }

    job_rows = (
        await db.execute(
            # Org'un TÜM işleri, dosya adı ne olursa olsun: konuk kendi dosyasını da yükleyebilir ve 24 saat sonra
            # o da gitmeli. Bu fonksiyon yalnızca konuk org'larda ve golden'da çağrılır (api/demo.py `_require_guest_org`,
            # zamanlayıcı `is_guest_org`, `demo_prefill --force`); gerçek bir şirkete asla.
            select(AnalysisJob).where(AnalysisJob.org_id == org_id)
        )
    ).scalars().all()
    job_ids = [str(j.id) for j in job_rows]
    counts["jobs"] = len(job_ids)

    ledger = await db.execute(delete(CanonicalTransaction).where(CanonicalTransaction.org_id == org_id))
    counts["ledger"] = int(ledger.rowcount or 0)
    # A person's single-row corrections belong to the data they corrected.
    await db.execute(delete(CategoryOverride).where(CategoryOverride.org_id == org_id))
    await db.execute(delete(OpenItem).where(OpenItem.org_id == org_id))
    await db.execute(delete(OpenItemMatch).where(OpenItemMatch.org_id == org_id))

    if job_ids:
        # Hard FK children first (NO ACTION would block the job delete).
        for label, model in (
            ("reports", Report),
            ("transactions", Transaction),
            ("anomalies", Anomaly),
            ("decision_logs", DecisionLog),
            ("held", HeldTransaction),
        ):
            result = await db.execute(
                delete(model)
                .where(model.job_id.in_(job_ids))
                .execution_options(synchronize_session=False)
            )
            counts[label] = int(result.rowcount or 0)

        # Unlink files no surviving job still references (shared clone path).
        for job in job_rows:
            if not job.file_path:
                continue
            try:
                others = (
                    await db.execute(
                        select(func.count())
                        .select_from(AnalysisJob)
                        .where(
                            AnalysisJob.file_path == job.file_path,
                            AnalysisJob.id != job.id,
                        )
                    )
                ).scalar_one()
                if others:
                    continue
                remove_job_files(job.file_path)   # the file and the original beside it
            except OSError:
                logger.warning(
                    "Demo purge: dosya silinemedi org=%s path=%s",
                    org_id,
                    job.file_path,
                )

        for job in job_rows:
            await db.delete(job)

    semantic = (
        await db.execute(
            select(CompanySemanticSnapshotRow).where(
                CompanySemanticSnapshotRow.org_id == org_id
            )
        )
    ).scalars().all()
    for row in semantic:
        await db.delete(row)
    counts["semantic"] = len(semantic)

    ctx_present = (
        await db.execute(
            select(CompanyContextSnapshot.id).where(
                CompanyContextSnapshot.org_id == org_id
            )
        )
    ).scalar_one_or_none()
    counts["context"] = 1 if ctx_present else 0

    await db.commit()

    # DB snapshot + Redis key in one shot (same pattern as DELETE /context).
    await invalidate_company_context(org_id, db)
    logger.info("Demo workspace purged: org=%s counts=%s", org_id, counts)
    return counts


async def purge_konuk_kimligi(db: AsyncSession, org_id: str) -> dict[str, int]:
    """Süresi dolan konuğun kimlik satırlarını sil: yalnızca `is_guest_org` org'u ve `@demo.local` kullanıcıları.

    Konuğun kullanıcısı ve org'u yalnızca `/demo/guest` için üretilmiştir (rastgele parola, uydurma e-posta);
    başka kimse onlara bağlı değildir. Kullanım sayacı da silinir. Başka bir org'un ya da gerçek bir kullanıcının
    satırına dokunulmaz: org konuk parmak izini taşımıyorsa hiçbir şey silinmez."""
    from sqlalchemy import text

    from app.models.user import User

    org = await db.get(Organization, org_id)
    if org is None or not is_guest_org(org):
        return {"users": 0, "orgs": 0}
    await db.execute(text("DELETE FROM usage_events WHERE org_id = :o"), {"o": org_id})
    from app.core.email_address import normalize_email

    demo_users = [
        u.id for u in (await db.execute(select(User).where(User.org_id == org_id))).scalars()
        if normalize_email(u.email).endswith("@demo.local")
    ]
    users = await db.execute(delete(User).where(User.id.in_(demo_users))) if demo_users else None
    orgs = await db.execute(delete(Organization).where(Organization.id == org_id))
    await db.commit()
    return {"users": int(users.rowcount or 0) if users is not None else 0, "orgs": int(orgs.rowcount or 0)}
