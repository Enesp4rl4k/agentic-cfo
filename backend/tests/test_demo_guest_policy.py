"""Demo konuğunun sınırları: kapsama (her rota taranır), temizlik (saat dışarıdan), tavan (yaşayan konuk, yükleme).

Saat bu dosyada hiç okunmaz: tüm anlar aşağıdaki sabitlerden gelir.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.api.access import PUBLIC_ROUTES
from app.config import get_settings
from app.main import app
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.erasure_record import OrgErasureRecord
from app.models.organization import Organization
from app.models.user import User
from app.services import demo_guest
from tests.api_helpers import bellek_istemcisi
from tests.golden_seed import _auth, _guest
from tests.test_route_access import _flat

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
TTL = 24

# Hiçbir koşulda konuğa açılmayacak yollar: biri GUEST_ALLOWED'a sızarsa test adıyla söyler.
NEVER = ("/billing", "/org/invite", "/org/members", "/org/create", "/org/switch", "/auth/api-key", "/erp/", "/integrations",
         "/connectors", "/email/", "/privacy", "/compliance", "/security", "/platform", "/pilot", "/smmm", "/open-banking",
         "/efatura", "/notifications/test-slack", "/alerts/channels", "/briefing/monday/release", "/tetikler", "/sync/",
         "/ceo/", "/audit/", "/chro/", "/cmo/", "/coo/", "/cto/", "/negotiation", "/authority")


def _routes() -> dict[tuple[str, str], object]:
    out: dict[tuple[str, str], object] = {}
    for r in _flat(app.routes):
        for method in r.methods - {"HEAD", "OPTIONS"}:
            out[(method, r.path)] = r
    return out


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "x", path)


# ── 1. Kapsama ───────────────────────────────────────────────────────────────────────────────────

def test_every_registered_route_is_refused_for_a_guest_unless_listed() -> None:
    routes = _routes()
    assert len(routes) > 300  # tarama gerçekten rotaları buluyor
    for (method, path), _ in routes.items():
        if (method, path) in PUBLIC_ROUTES:
            continue  # kimliksiz rotalar: konuk belirteci taşımaz
        listed = (method, path) in demo_guest.GUEST_ALLOWED
        decided = demo_guest.allowed_template(method, _concrete(path)) is not None
        assert decided == listed, f"{method} {path}: listed={listed} ama konuk kararı={decided}"


def test_every_listed_route_exists_and_is_authenticated() -> None:
    routes = _routes()
    for key in demo_guest.GUEST_ALLOWED:
        assert key in routes, f"GUEST_ALLOWED'da olmayan rota: {key}"
        assert key not in PUBLIC_ROUTES, key


def test_nothing_that_sends_spends_or_manages_people_is_ever_listed() -> None:
    for method, path in demo_guest.GUEST_ALLOWED:
        short = path.removeprefix(demo_guest.API)
        assert not short.startswith(NEVER), f"konuğa açılmaması gereken rota: {method} {path}"


def test_an_unknown_route_is_refused_by_default() -> None:
    assert demo_guest.allowed_template("GET", "/api/v1/yeni-bir-rota") is None
    assert demo_guest.allowed_template("DELETE", "/api/v1/ledger/summary") is None  # yöntem de anahtarın parçası
    assert demo_guest.allowed_template("GET", "/api/v1/ledger/summary/") is not None


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest.fixture(autouse=True)
def _demo_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_mode", True)


@pytest.mark.asyncio
async def test_a_guest_is_refused_in_plain_turkish_and_a_normal_user_is_not(client) -> None:
    g = await _guest(client)
    for method, path in (("POST", "/api/v1/billing/checkout"), ("GET", "/api/v1/org/members"),
                         ("POST", "/api/v1/org/invite"), ("POST", "/api/v1/auth/api-key"),
                         ("POST", "/api/v1/ceo/analyze"), ("POST", "/api/v1/compliance/org-erasure/request")):
        r = await client.request(method, path, headers=_auth(g), json={})
        assert r.status_code == 403, (method, path, r.text)
        assert r.json()["error"] == demo_guest.REFUSED
    assert (await client.get("/api/v1/ledger/summary", headers=_auth(g))).status_code != 403
    assert (await client.get("/api/v1/auth/me", headers=_auth(g))).status_code == 200

    from tests.api_helpers import kullanici

    headers, _org, _uid = await kullanici(client, "gercek@example.com")
    r = await client.get("/api/v1/org/members", headers=headers)
    assert r.json().get("error") != demo_guest.REFUSED


# ── 2. Temizlik ──────────────────────────────────────────────────────────────────────────────────

async def _age(client, org_id: str, created: datetime) -> None:
    async with client._maker() as db:
        (await db.get(Organization, org_id)).created_at = created
        await db.commit()


@pytest.mark.asyncio
async def test_the_purge_erases_expired_guests_with_uploads_keeps_the_rest_and_is_idempotent(client, tmp_path, monkeypatch) -> None:
    from app.scheduler import _purge_expired_guests

    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    old, fresh = await _guest(client), await _guest(client)
    old_org, fresh_org = old["user"]["org_id"], fresh["user"]["org_id"]
    own, shared = tmp_path / "konugun_dosyasi.csv", tmp_path / "golden_ortak.csv"
    own.write_text("a,b\n1,2\n", encoding="utf-8")
    shared.write_text("a,b\n3,4\n", encoding="utf-8")
    async with client._maker() as db:
        golden_org = (await db.execute(select(Organization.id).where(Organization.slug == "demo-golden"))).scalar_one()
        for job in (await db.execute(select(AnalysisJob).where(AnalysisJob.org_id == str(golden_org)))).scalars():
            job.file_path = str(shared)
        for job in (await db.execute(select(AnalysisJob).where(AnalysisJob.org_id == old_org))).scalars():
            job.file_path = str(shared)  # klon, golden'ın dosyasını paylaşır
        db.add(AnalysisJob(status=JobStatus.COMPLETED, filename="x.csv", file_path=str(own), file_type="csv",
                           org_id=old_org, user_id=old["user"]["user_id"]))
        await db.commit()
    await _age(client, old_org, NOW - timedelta(hours=TTL + 1))
    await _age(client, fresh_org, NOW - timedelta(hours=1))

    async with client._maker() as db:
        assert await _purge_expired_guests(db, ttl_hours=TTL, now=NOW) == 1
    async with client._maker() as db:
        assert await db.get(Organization, old_org) is None
        assert await db.get(User, old["user"]["user_id"]) is None
        assert (await db.execute(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.org_id == old_org))).scalar_one() == 0
        assert await db.get(Organization, fresh_org) is not None  # süresi dolmadı
        assert (await db.execute(select(func.count()).select_from(OrgErasureRecord))).scalar_one() == 1  # mezar taşı
        assert (await db.execute(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.org_id == str(golden_org)))).scalar_one() >= 1
    assert not own.exists()      # konuğun yüklediği dosya gitti
    assert shared.exists()       # golden'ın dosyasına dokunulmadı
    async with client._maker() as db:
        assert await _purge_expired_guests(db, ttl_hours=TTL, now=NOW) == 0  # ikinci çalıştırma: yapacak şey yok
    async with client._maker() as db:
        assert await _purge_expired_guests(db, ttl_hours=TTL, now=NOW + timedelta(hours=TTL + 2)) == 1  # sonra taze olan da


# ── 3. Tavan ─────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_alive_guests_are_counted_by_the_injected_clock(client) -> None:
    await _guest(client)
    await _guest(client)
    async with client._maker() as db:
        for org in (await db.execute(select(Organization).where(Organization.is_demo_guest.is_(True)))).scalars():
            org.created_at = NOW - timedelta(hours=1)
        await db.commit()
    async with client._maker() as db:
        assert await demo_guest.alive_guest_count(db, NOW, TTL) == 2
        assert await demo_guest.alive_guest_count(db, NOW + timedelta(hours=TTL), TTL) == 0  # süreleri doldu


@pytest.mark.asyncio
async def test_a_full_demo_refuses_a_new_guest_politely_and_mints_nothing(client, monkeypatch) -> None:
    await _guest(client)
    monkeypatch.setattr(demo_guest, "GUEST_MAX_ALIVE", 0)
    r = await client.post("/api/v1/demo/guest")
    assert r.status_code == 503
    assert r.json()["error"] == demo_guest.CAPACITY_MESSAGE
    async with client._maker() as db:
        assert (await db.execute(select(func.count()).select_from(Organization).where(Organization.is_demo_guest.is_(True)))).scalar_one() == 1


@pytest.mark.asyncio
async def test_a_guest_upload_over_the_size_or_count_limit_is_refused_politely(client, monkeypatch) -> None:
    g = await _guest(client)
    files = {"file": ("x.csv", b"tarih,tutar\n2026-01-01,10\n" * 20, "text/csv")}
    monkeypatch.setattr(demo_guest, "GUEST_MAX_UPLOAD_BYTES", 100)
    r = await client.post("/api/v1/upload", headers=_auth(g), files=files)
    assert r.status_code == 413
    assert r.json()["error"] == demo_guest.UPLOAD_SIZE_MESSAGE

    monkeypatch.undo()
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    async with client._maker() as db:
        for i in range(demo_guest.GUEST_MAX_UPLOADS):
            db.add(AnalysisJob(status=JobStatus.COMPLETED, filename=f"{i}.csv", file_path=f"x{i}", file_type="csv",
                               org_id=g["user"]["org_id"], user_id=g["user"]["user_id"]))
        await db.commit()
    r = await client.post("/api/v1/upload", headers=_auth(g), files=files)
    assert r.status_code == 429
    assert r.json()["error"] == demo_guest.UPLOAD_LIMIT_MESSAGE


# ── 4. Ortak rapor dosyası, sayaçlar ve sıfırlama ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_purging_a_guest_keeps_the_golden_report_file_and_says_so(client, tmp_path, monkeypatch) -> None:
    from app.models.report import Report
    from app.scheduler import _purge_expired_guests

    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    g = await _guest(client)
    org = g["user"]["org_id"]
    golden_xlsx, own_xlsx = tmp_path / "golden_rapor.xlsx", tmp_path / "konuk_rapor.xlsx"
    golden_xlsx.write_bytes(b"golden")
    own_xlsx.write_bytes(b"konuk")
    async with client._maker() as db:
        golden_org = (await db.execute(select(Organization.id).where(Organization.slug == "demo-golden"))).scalar_one()
        golden_jobs = (await db.execute(select(AnalysisJob.id).where(AnalysisJob.org_id == str(golden_org)))).scalars().all()
        for report in (await db.execute(select(Report).where(Report.job_id.in_(golden_jobs)))).scalars():
            report.file_path = str(golden_xlsx)
        guest_job = (await db.execute(select(AnalysisJob).where(AnalysisJob.org_id == org))).scalars().first()
        for report in (await db.execute(select(Report).where(Report.job_id == guest_job.id))).scalars():
            report.file_path = str(golden_xlsx)  # klon, golden'ın rapor dosyasını paylaşır
        db.add(Report(job_id=guest_job.id, report_type="x", report_format=(await db.execute(select(Report.report_format))).scalars().first(),
                      data={}, file_path=str(own_xlsx)))
        await db.commit()
    await _age(client, org, NOW - timedelta(hours=TTL + 1))
    async with client._maker() as db:
        assert await _purge_expired_guests(db, ttl_hours=TTL, now=NOW) == 1
    assert golden_xlsx.exists() and golden_xlsx.read_bytes() == b"golden"
    assert not own_xlsx.exists()
    async with client._maker() as db:
        counts = (await db.execute(select(OrgErasureRecord.counts))).scalars().one()
        assert counts["_files"]["kept_shared"] >= 1
        assert (await db.execute(select(func.count()).select_from(Report).where(Report.file_path == str(golden_xlsx)))).scalar_one() >= 1


@pytest.mark.asyncio
async def test_reset_does_not_give_the_upload_allowance_back(client, monkeypatch) -> None:
    from app.services.usage_meter import record_usage_event

    g = await _guest(client)
    org = g["user"]["org_id"]
    async with client._maker() as db:
        for i in range(demo_guest.GUEST_MAX_UPLOADS):
            db.add(AnalysisJob(status=JobStatus.COMPLETED, filename=f"{i}.csv", file_path=f"x{i}", file_type="csv",
                               org_id=org, user_id=g["user"]["user_id"]))
            await record_usage_event(org, "upload", db=db)
        await db.commit()
    files = {"file": ("x.csv", b"tarih,tutar\n2026-01-01,10\n", "text/csv")}
    assert (await client.post("/api/v1/upload", headers=_auth(g), files=files)).status_code == 429
    assert (await client.delete("/api/v1/demo/reset", headers=_auth(g))).status_code == 200
    async with client._maker() as db:
        assert (await db.execute(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.org_id == org, AnalysisJob.user_id.is_not(None)))).scalar_one() == 0
    r = await client.post("/api/v1/upload", headers=_auth(g), files=files)
    assert r.status_code == 429 and r.json()["error"] == demo_guest.UPLOAD_LIMIT_MESSAGE


@pytest.mark.asyncio
async def test_reset_does_not_allow_a_second_seed_within_the_day(client, monkeypatch) -> None:
    import app.worker

    async def _no_queue(job_id, *a, **k):
        return "queued"

    monkeypatch.setattr(app.worker, "enqueue_analysis", _no_queue)
    g = await _guest(client)
    assert (await client.delete("/api/v1/demo/reset", headers=_auth(g))).status_code == 200  # klonun hazır analizini sil
    first = await client.post("/api/v1/demo/seed", headers=_auth(g))
    assert first.status_code == 200 and first.json()["data"]["is_new"] is True, first.text
    assert (await client.delete("/api/v1/demo/reset", headers=_auth(g))).status_code == 200
    second = await client.post("/api/v1/demo/seed", headers=_auth(g))
    assert second.status_code == 429
    assert second.json()["error"] == demo_guest.SEED_LIMIT_MESSAGE
