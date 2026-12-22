"""Demo konuğunun sınırları: hangi rotalara girebilir, kaç konuk yaşayabilir, ne kadar dosya yükleyebilir.

Bir konuk (`POST /demo/guest`) kendi atılabilir çalışma alanında OWNER'dır. Sınırı bu rol çizmez; burası çizer:

* KAPSAMA: konuk, `GUEST_ALLOWED` listesinde olmayan hiçbir rotaya giremez. Dışarıya bir şey gönderen (e-posta, davet,
  webhook, entegrasyon, dışa aktarma), para harcatan (faturalama, serbest yapay zekâ analizi) ya da kullanıcı/rol
  yöneten rota listede YOKTUR. Yeni eklenen bir rota da varsayılan olarak konuğa kapalıdır: listeye bilinçli eklenmesi
  gerekir. Kapı tek yerdedir: `api.auth.get_current_user` (ve akış bileti `access.stream_ticket_user`) `enforce`'u çağırır.
  `tests/test_demo_guest_policy.py` kayıtlı her rotayı tarar.
* SINIR: aynı anda yaşayan konuk sayısı ve konuk başına yükleme sayısı / boyutu.

SAHİP KARARI BEKLİYOR: aşağıdaki üç sayıyı sahip henüz belirlemedi; temkinli varsayılanlardır.
`app/config.py` bilerek değiştirilmedi (satır tavanında); sahip karar verince buradaki sabitler ya da ayarlar güncellenir.
"""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

# ── SAHİP KARARI BEKLİYOR ────────────────────────────────────────────────────────────────────────
GUEST_MAX_ALIVE = 50                      # aynı anda yaşayan (süresi dolmamış) konuk çalışma alanı
GUEST_MAX_UPLOADS = 3                     # konuk başına yüklenen dosya (analiz) sayısı
GUEST_MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # tek yükleme isteğinin toplam boyutu (5 MiB)
GUEST_SEED_WINDOW = timedelta(hours=24)   # `POST /demo/seed`: konuk başına bu pencerede bir tam analiz
# ─────────────────────────────────────────────────────────────────────────────────────────────────

API = "/api/v1"
UPLOAD_ROUTES = frozenset({("POST", f"{API}/upload"), ("POST", f"{API}/veri/ekle")})

REFUSED = "Bu özellik demo hesabında kapalı. Kendi hesabınızla giriş yaparak kullanabilirsiniz."
UPLOAD_LIMIT_MESSAGE = (
    f"Demo hesabında en fazla {GUEST_MAX_UPLOADS} dosya yükleyebilirsiniz. Sıfırlamak için demoyu yeniden başlatın "
    "ya da kendi hesabınızı açın."
)
UPLOAD_SIZE_MESSAGE = f"Demo hesabında yükleme en fazla {GUEST_MAX_UPLOAD_BYTES // (1024 * 1024)} MB olabilir."
SEED_LIMIT_MESSAGE = "Örnek analiz bugün zaten başlatıldı. Sıfırlamış olsanız da yarın yeniden başlatabilirsiniz."
SEED_RESOURCE = "demo_seed"
CAPACITY_MESSAGE = "Demo şu an çok yoğun. Lütfen birkaç dakika sonra tekrar deneyin."

_READ = (
    "/auth/me", "/baslangic", "/jobs", "/context/{org_id}", "/demo/status", "/dashboard/{job_id}", "/analysis/{job_id}",
    "/analysis/{job_id}/transactions", "/analysis/{job_id}/domains", "/analysis/{job_id}/domains/{domain}",
    "/analysis/{job_id}/decision-packet", "/analyses/held", "/anomalies/{job_id}", "/alerts/top/{job_id}",
    "/alerts/digest/latest", "/alerts/digest/{job_id}", "/brief/morning", "/comparison/jobs", "/data/freshness",
    "/held-rows", "/held-rows/account-questions", "/held-rows/direction-mappings", "/held-rows/file-questions",
    "/held-rows/transfer-proposals", "/ledger/cash-radar", "/ledger/cash-radar.csv",
    "/ledger/counterparty-aliases",
    "/ledger/counterparty-aliases/{alias_id}/rows", "/ledger/open-items", "/ledger/payment-behaviour",
    "/ledger/plan-changes", "/ledger/possible-duplicates", "/ledger/rows/{row_id}/alias-proposal",
    "/ledger/settlements/proposed", "/ledger/summary", "/notifications", "/org/me", "/org/me/size-profile",
    "/org/me/tax-rates", "/org/me/materiality", "/org/base-currency", "/reports/{job_id}",
    "/reports/{job_id}/executive-pdf", "/reports/{report_id}/download", "/semantic/me", "/semantic/me/brief",
    "/semantic/me/history", "/semantic/me/live-status", "/semantic/me/metrics/{metric_id:path}", "/stream/{job_id}",
    "/transactions/{transaction_id}", "/veri/turler", "/chat/sessions", "/chat/sessions/{session_id}/history",
)
# Yalnızca konuğun kendi atılabilir çalışma alanındaki veriyi değiştirenler + yükleme + sohbet (LLM bütçesi
# konuk için ayrıca sınırlıdır: platform/llm_budget.py).
_WRITE = (
    ("POST", "/upload"), ("POST", "/veri/ekle"), ("POST", "/stream/{job_id}/ticket"), ("POST", "/ws/ticket"),
    ("POST", "/chat/job/{job_id}"), ("DELETE", "/chat/sessions/{session_id}"),
    ("POST", "/held-rows/release"), ("POST", "/held-rows/reject"), ("POST", "/held-rows/file-direction"),
    ("POST", "/held-rows/account-questions/answer"), ("POST", "/held-rows/transfer-proposals/answer"),
    ("DELETE", "/held-rows/direction-mappings/{mapping_id}"),
    ("POST", "/ledger/rows/{row_id}/resolve"), ("POST", "/ledger/settlements/{match_id}/resolve"),
    ("POST", "/ledger/settlements/{match_id}/undo"), ("POST", "/ledger/counterparty-aliases"),
    ("DELETE", "/ledger/counterparty-aliases/{alias_id}"), ("POST", "/ledger/plan-changes"),
    ("POST", "/ledger/plan-changes/{change_id}/approve"), ("POST", "/ledger/plan-changes/{change_id}/reject"),
    ("POST", "/ledger/plan-changes/{change_id}/withdraw"), ("PATCH", "/transactions/{transaction_id}/category"),
    ("PATCH", "/notifications/read-all"), ("PATCH", "/notifications/{notification_id}/read"),
    ("PATCH", "/anomalies/{anomaly_id}/acknowledge"), ("PATCH", "/alerts/{alert_id}/acknowledge"),
    ("POST", "/alerts/acknowledge/{job_id}/{alert_fingerprint}"), ("DELETE", "/demo/reset"), ("POST", "/demo/seed"),
)
GUEST_ALLOWED: frozenset[tuple[str, str]] = frozenset(
    [("GET", f"{API}{p}") for p in _READ] + [(m, f"{API}{p}") for m, p in _WRITE]
)


def _pattern(template: str) -> re.Pattern[str]:
    out = re.sub(r"\{[^}/:]+:path\}", ".+", template)
    out = re.sub(r"\{[^}/]+\}", "[^/]+", out)
    return re.compile(f"^{out}$")


_COMPILED: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
for _method, _template in sorted(GUEST_ALLOWED):
    _COMPILED.setdefault(_method, []).append((_template, _pattern(_template)))


def allowed_template(method: str, path: str) -> str | None:
    """The `GUEST_ALLOWED` template this request matches, or None (refused). Unknown means refused."""
    path = path.rstrip("/") or "/"
    for template, pattern in _COMPILED.get(method.upper(), ()):
        if pattern.match(path):
            return template
    return None


async def alive_guest_count(db: AsyncSession, now: Any, ttl_hours: int) -> int:
    """Konuk çalışma alanları: süresi dolmamış olanlar (saat dışarıdan verilir)."""
    from app.models.organization import Organization

    return int((await db.execute(
        select(func.count()).select_from(Organization).where(
            Organization.is_demo_guest.is_(True), Organization.created_at >= now - timedelta(hours=ttl_hours))
    )).scalar_one())


async def refuse_if_full(db: AsyncSession, now: Any, ttl_hours: int) -> None:
    """Yeni konuk açılmadan önce: yaşayan konuk sayısı tavandaysa nazik bir 503."""
    if await alive_guest_count(db, now, ttl_hours) >= GUEST_MAX_ALIVE:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=CAPACITY_MESSAGE)


async def usage_count(db: AsyncSession, org_id: Any, resource: str, since: Any = None) -> int:
    """Kullanım olayları (`usage_events`): sıfırlamanın silmediği, şirket silinirken gidenler."""
    from app.models.usage_event import UsageEvent

    q = select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
        UsageEvent.org_id == str(org_id), UsageEvent.resource == resource)
    if since is not None:
        q = q.where(UsageEvent.recorded_at >= since)
    return int((await db.execute(q)).scalar_one())


async def refuse_if_seeded(db: AsyncSession, org_id: Any, now: Any) -> None:
    """Örnek analiz konuk başına pencerede bir kez başlar; sıfırlamak hakkı geri vermez."""
    if await usage_count(db, org_id, SEED_RESOURCE, now - GUEST_SEED_WINDOW) >= 1:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=SEED_LIMIT_MESSAGE)


async def _check_upload(request: Request, db: AsyncSession, org_id: Any) -> None:
    from app.models.analysis_job import AnalysisJob

    raw = request.headers.get("content-length", "")
    if not raw.isdigit() or int(raw) > GUEST_MAX_UPLOAD_BYTES:  # boyutu bilinmeyen istek de reddedilir
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=UPLOAD_SIZE_MESSAGE)
    jobs = (await db.execute(
        select(func.count()).select_from(AnalysisJob).where(
            AnalysisJob.org_id == str(org_id), AnalysisJob.user_id.is_not(None))
    )).scalar_one()
    # Yükleme olayları `DELETE /demo/reset` ile silinmez: sıfırlama sayacı sıfırlayamaz. İkisinden büyüğü geçerli.
    used = max(int(jobs), await usage_count(db, org_id, "upload"))
    if used >= GUEST_MAX_UPLOADS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=UPLOAD_LIMIT_MESSAGE)


async def enforce(request: Request, db: AsyncSession, org_id: Any) -> None:
    """Konuk için tek kapı: listede olmayan rota 403; yükleme rotalarında sayı ve boyut sınırı. Asla başka org'a dokunmaz."""
    template = allowed_template(request.method, request.url.path)
    if template is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=REFUSED)
    if (request.method.upper(), template) in UPLOAD_ROUTES:
        await _check_upload(request, db, org_id)
