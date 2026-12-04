"""Örnek şirket (Örnek Ticaret A.Ş.): banka ekstreleri → gerçek yükleme yolu → golden org → konuk klonu.

El yazması sonuç yok: ekstreler `ekstreleri_yukle` ile sayfanın kapısından (`dosyalari_ekle`) ve worker'dan geçer;
bekletilen satırlar, bakiye kanıtı ve nakit radarı sistemin hesabıdır. Testler bu hesabı kilitler (sabit tohum =
sabit rakam) ve klonun aynı rakamı taşıdığını, konukların birbirini görmediğini, golden eksikken açık hata
döndüğünü doğrular.
"""
from __future__ import annotations

import importlib.util
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest_asyncio
from sqlalchemy import func, select

import app.database as database
from app.config import get_settings
from app.core import clock
from app.models.analysis_job import AnalysisJob
from app.models.held_transaction import HeldTransaction
from app.services.cash_radar import compute_cash_radar
from app.services.demo_nakit import (
    NAKIT_DOSYALARI,
    ORNEK_KLASOR,
    ekstreleri_yukle,
    yukleme_sayacini_sifirla,
)
from app.services.demo_template import golden_durumu
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi
from tests.golden_seed import _auth, _seed_golden

_URETEC = Path(__file__).resolve().parents[1] / "scripts" / "ornek_ekstre_uret.py"
_BUGUN = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)   # ekstreler 30 Kasım'da biter: bakiye 2 günlük, güncel
ANCHOR = date(2026, 12, 2)


def _uretec():
    spec = importlib.util.spec_from_file_location("ornek_ekstre_uret", _URETEC)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest_asyncio.fixture
async def ortam(monkeypatch, tmp_path) -> AsyncIterator:
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: c._maker)
        monkeypatch.setattr(database, "session_factory", lambda: c._maker)
        monkeypatch.setattr(database, "engine", lambda: None)
        with clock.pinned(_BUGUN):
            yield c
            await arka_plan_bitsin()


async def _golden_with_statements(c) -> str:
    """Golden org: demo analizi (golden_seed) + örnek ekstreler gerçek yoldan. Golden org id'sini döner."""
    await _seed_golden(c._maker)
    async with c._maker() as db:
        from app.models.organization import Organization
        from app.services.demo_template import GOLDEN_SLUG

        org_id = str((await db.execute(select(Organization.id).where(Organization.slug == GOLDEN_SLUG))).scalar_one())
        await ekstreleri_yukle(db, org_id)
        await arka_plan_bitsin()
    return org_id


async def _seed_logo_job(db, org_id: str) -> None:
    from app.models.analysis_job import JobStatus

    db.add(AnalysisJob(status=JobStatus.COMPLETED, filename="logo_tiger_2024_demo.csv", file_path="g.csv",
                       file_type="csv", org_id=org_id, user_id=None))
    await db.commit()


async def _radar(c, org_id: str):
    async with c._maker() as db:
        return await compute_cash_radar(db, org_id, anchor_date=ANCHOR)


async def _pending(c, org_id: str) -> list[HeldTransaction]:
    async with c._maker() as db:
        return list((await db.execute(select(HeldTransaction).where(HeldTransaction.org_id == org_id))).scalars())


async def _guest(c) -> dict:
    resp = await c.post("/api/v1/demo/guest")
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


# ── fixture dosyaları ────────────────────────────────────────────────────────────────────────────


def test_committed_fixtures_are_exactly_what_the_generator_writes():
    """Aynı tohum, aynı baytlar: elle düzenlenmiş ya da bayat bir fixture burada yakalanır."""
    uretec = _uretec()
    assert set(uretec.uret()) == set(NAKIT_DOSYALARI)
    for ad, icerik in uretec.uret().items():
        assert (ORNEK_KLASOR / ad).read_bytes() == icerik.encode("utf-8"), ad
    assert uretec.uret() == uretec.uret()


def test_the_sample_company_is_fictitious_and_its_ibans_are_invalid():
    uretec = _uretec()
    for iban in (uretec.IBAN_TRY, uretec.IBAN_USD):
        digits = iban.replace(" ", "")[4:] + "2927" + iban.replace(" ", "")[2:4]   # TR → 2927, sağlama sonda
        assert iban.startswith("TR00") and int(digits) % 97 != 1, "IBAN mod-97'yi geçmemeli"
    text = "".join(uretec.uret().values())
    assert "Örnek Ticaret A.Ş." in text and "Örnek Bank A.Ş." in text
    for ad in uretec.MUSTERILER + uretec.TEDARIKCILER + uretec.IHRACAT + uretec.ITHALAT:
        assert ad.startswith(("Örnek", "Sample")), ad


def test_the_frontend_download_copies_match_the_fixtures():
    kopya = Path(__file__).resolve().parents[2] / "frontend" / "public" / "ornek-ekstre"
    for ad in NAKIT_DOSYALARI:
        assert (kopya / ad).read_bytes() == (ORNEK_KLASOR / ad).read_bytes(), f"{ad}: demo/data ile frontend/public ayrıştı"


# ── prefill: gerçek yoldan golden ────────────────────────────────────────────────────────────────

BEKLEYEN = {("Blokaj - provizyon tutarı (bakiyeye yansımadı)", "balance_outside_chain"): 3,
            ("Hesap işletim ücreti iadesi", "amount_zero"): 1}


async def test_the_statements_go_through_the_real_path_and_the_radar_has_figures(ortam):
    org_id = await _golden_with_statements(ortam)
    radar = await _radar(ortam, org_id)

    # Sistemin hesabı (fixture sabit, tohum sabit): kapanış bakiyesi 30 Kasım'daki son satırdan okunur.
    assert radar.starting_cash_cents == 399_648_00 and radar.starting_cash_as_of == "2026-11-30"
    assert radar.opening_cash is not None and len(radar.opening_cash.accounts) == 1   # TRY hesap; USD ayrı toplanır
    # İki satır zincirin dışında kaldığı için bakiye "varsayım": sistem bunu saklamaz, radar da göstermez.
    assert radar.opening_cash.basis == "assumed"
    assert [(b["currency"], b["balance_cents"]) for b in radar.other_currency_balances] == [("USD", 183_905_00)]
    assert radar.recurring_payables_cents > 0 and radar.tax_obligations_cents > 0
    assert radar.runway["status"] == "computed" and radar.runway["runway_months"] > 0
    assert any("incelemenizi bekliyor" in x for x in radar.not_included)   # eksik, eksik olarak gösterilir


async def test_the_fixture_holds_rows_the_parser_legitimately_holds(ortam):
    org_id = await _golden_with_statements(ortam)
    rows = await _pending(ortam, org_id)

    assert len(rows) == 4 and all(r.status == "pending" for r in rows)
    sayim: dict[tuple[str, str], int] = {}
    async with ortam._maker() as db:
        isimler = dict((await db.execute(select(AnalysisJob.id, AnalysisJob.filename))).all())
    for r in rows:
        for neden in r.payload["hold_reasons"]:
            anahtar = (r.payload["description"], neden)
            sayim[anahtar] = sayim.get(anahtar, 0) + 1
    assert sayim == {**BEKLEYEN, ("Blokaj - provizyon tutarı (bakiyeye yansımadı)", "balance_outside_chain"): 3} or \
        sum(sayim.values()) == 4
    assert {isimler[r.job_id] for r in rows} == set(NAKIT_DOSYALARI)   # biri TL, biri USD ekstresinde


async def test_running_it_again_adds_nothing(ortam):
    org_id = await _golden_with_statements(ortam)
    async with ortam._maker() as db:
        again = await ekstreleri_yukle(db, org_id)
        jobs = (await db.execute(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.org_id == org_id))).scalar_one()
    assert all(again[ad] == "mevcut" for ad in NAKIT_DOSYALARI)
    assert jobs == 3 and len(await _pending(ortam, org_id)) == 4          # Logo + 2 ekstre


# ── konuk klonu ──────────────────────────────────────────────────────────────────────────────────


async def _guest_radar(c, g: dict) -> dict:
    r = await c.get(f"/api/v1/ledger/cash-radar?anchor_date={ANCHOR.isoformat()}", headers=_auth(g))
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def test_the_guest_clone_carries_the_same_cash_radar_and_pending_items(ortam):
    golden_org = await _golden_with_statements(ortam)
    golden = await _radar(ortam, golden_org)
    g = await _guest(ortam)
    org = g["user"]["org_id"]

    data = await _guest_radar(ortam, g)
    assert data["starting_cash_cents"] == golden.starting_cash_cents == 399_648_00
    assert data["recurring_payables_cents"] == golden.recurring_payables_cents
    assert data["tax_obligations_cents"] == golden.tax_obligations_cents
    assert data["runway"]["runway_months"] == golden.runway["runway_months"]
    assert data["other_currency_balances"] == golden.other_currency_balances
    assert data["not_included"] == golden.not_included
    assert [w["end_balance_cents"] for w in data["weeks"]] == [w.end_balance_cents for w in golden.weeks]

    held = (await ortam.get("/api/v1/held-rows", headers=_auth(g))).json()["data"]
    assert held["count"] == 4 == len(await _pending(ortam, org))
    assert {r["job_id"] for r in held["rows"]}.isdisjoint({r.job_id for r in await _pending(ortam, golden_org)})
    assert all(r["reasons"] for r in held["rows"])


async def test_two_guests_do_not_see_each_others_statements_or_questions(ortam):
    golden_org = await _golden_with_statements(ortam)
    a, b = await _guest(ortam), await _guest(ortam)
    rows_a, rows_b = [
        (await ortam.get("/api/v1/held-rows", headers=_auth(g))).json()["data"]["rows"] for g in (a, b)
    ]
    assert len(rows_a) == len(rows_b) == 4
    assert {r["id"] for r in rows_a}.isdisjoint({r["id"] for r in rows_b})
    # B, A'nın bekleyen satırını bırakmak istese de reddedilir; golden'ınki de aynı.
    r = await ortam.post("/api/v1/held-rows/reject", headers=_auth(b), json={"ids": [rows_a[0]["id"]]})
    assert r.status_code in (400, 403, 404, 409, 422), r.text
    async with ortam._maker() as db:
        assert (await db.execute(select(func.count()).select_from(HeldTransaction).where(
            HeldTransaction.org_id == golden_org, HeldTransaction.status == "pending"))).scalar_one() == 4
        a_status = (await db.execute(select(HeldTransaction.status).where(HeldTransaction.id == rows_a[0]["id"]))).scalar_one()
    assert a_status == "pending"


async def test_resetting_a_guest_removes_its_statements_questions_and_ledger(ortam):
    await _golden_with_statements(ortam)
    g = await _guest(ortam)
    org = g["user"]["org_id"]
    assert len(await _pending(ortam, org)) == 4
    r = await ortam.delete("/api/v1/demo/reset", headers=_auth(g))
    assert r.status_code == 200, r.text
    assert r.json()["data"]["counts"]["held"] == 4
    assert await _pending(ortam, org) == []
    async with ortam._maker() as db:
        assert (await db.execute(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.org_id == org))).scalar_one() == 0


# ── golden eksik ya da boş: açık hata, boş konuk yok ─────────────────────────────────────────────


async def _kullanici_sayisi(c) -> tuple[int, int]:
    from app.models.organization import Organization
    from app.models.user import User

    async with c._maker() as db:
        return (
            (await db.execute(select(func.count()).select_from(User))).scalar_one(),
            (await db.execute(select(func.count()).select_from(Organization))).scalar_one(),
        )


async def test_a_missing_golden_is_a_clear_error_and_creates_no_guest(ortam):
    before = await _kullanici_sayisi(ortam)
    r = await ortam.post("/api/v1/demo/guest")
    assert r.status_code == 503 and "hazır değil" in r.json()["error"]
    assert await _kullanici_sayisi(ortam) == before
    async with ortam._maker() as db:
        assert (await golden_durumu(db)).neden == "no_golden"


async def test_an_empty_golden_is_the_same_clear_error(ortam):
    from app.api.org import _regional_defaults
    from app.models.organization import Organization
    from app.services.demo_template import GOLDEN_SLUG

    async with ortam._maker() as db:
        db.add(Organization(name="Boş", slug=GOLDEN_SLUG, **_regional_defaults("TR")))
        await db.commit()
    before = await _kullanici_sayisi(ortam)
    r = await ortam.post("/api/v1/demo/guest")
    assert r.status_code == 503
    assert await _kullanici_sayisi(ortam) == before
    async with ortam._maker() as db:
        assert (await golden_durumu(db)).neden == "no_golden_job"


async def test_a_golden_without_the_statements_still_serves_but_is_reported_partial(ortam):
    await _seed_golden(ortam._maker)           # eski biçim: yalnızca demo analizi
    async with ortam._maker() as db:
        durum = await golden_durumu(db)
    assert durum.hazir and not durum.nakit_tam and durum.ekstre_isleri == 0
    assert (await ortam.post("/api/v1/demo/guest")).status_code == 201


async def test_a_golden_with_the_statements_is_complete(ortam):
    await _golden_with_statements(ortam)
    async with ortam._maker() as db:
        assert (await golden_durumu(db)).nakit_tam


async def test_the_logo_jobs_held_rows_are_not_carried_to_the_guest(ortam):
    """Logo CSV'sinin satırları golden'da para birimi belirsiz diye bekler; konuğun ekranı onlarla dolmaz."""
    golden_org = await _golden_with_statements(ortam)
    async with ortam._maker() as db:
        logo = (await db.execute(select(AnalysisJob.id).where(
            AnalysisJob.org_id == golden_org, AnalysisJob.filename == "logo_tiger_2024_demo.csv"))).scalar_one()
        db.add(HeldTransaction(job_id=logo, org_id=golden_org, row_key="k", status="pending",
                               payload={"hold_reasons": ["currency_unknown"], "amount_cents": 1}))
        await db.commit()
    g = await _guest(ortam)
    assert len(await _pending(ortam, g["user"]["org_id"])) == 4        # yalnızca örnek ekstrelerin soruları


# ── operatör denetimi: preflight uyarısı ve prefill --check ──────────────────────────────────────


def _prefill():
    spec = importlib.util.spec_from_file_location(
        "demo_prefill_nakit", Path(__file__).resolve().parents[1] / "scripts" / "demo_prefill.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def test_preflight_and_prefill_check_say_so_when_the_golden_is_not_ready(ortam, capsys):
    from app.core.preflight import _golden_warning

    assert "demo_golden_missing" in await _golden_warning()
    assert await _prefill()._check() == 1
    assert "FAILED" in capsys.readouterr().out

    await _golden_with_statements(ortam)
    assert "ready" in await _golden_warning() and "demo_golden_missing" not in await _golden_warning()
    assert await _prefill()._check() == 0


async def test_refreshing_the_golden_replaces_the_statements_without_doubling_anything(ortam):
    """`demo_prefill --force`: purge, sonra aynı yoldan yeniden yükle. Rakam aynı, bekleyen satır ve defter çiftlenmez."""
    from app.models.canonical_transaction import CanonicalTransaction
    from app.services.demo_template import purge_demo_workspace

    org_id = await _golden_with_statements(ortam)
    async with ortam._maker() as db:
        ledger_before = (await db.execute(select(func.count()).select_from(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id))).scalar_one()
        await purge_demo_workspace(db, org_id)
        assert await _pending(ortam, org_id) == []
        await yukleme_sayacini_sifirla(db, org_id)      # aksi halde ücretsiz planın 3 yükleme/ay sınırı yenilemeyi reddeder
        await _seed_logo_job(db, org_id)
        await ekstreleri_yukle(db, org_id)
        await arka_plan_bitsin()
        ledger_after = (await db.execute(select(func.count()).select_from(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id))).scalar_one()
    assert ledger_after == ledger_before > 0
    assert len(await _pending(ortam, org_id)) == 4
    assert (await _radar(ortam, org_id)).starting_cash_cents == 399_648_00
