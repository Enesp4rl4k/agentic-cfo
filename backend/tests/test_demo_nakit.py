"""Örnek şirket (Örnek Ticaret A.Ş.): banka ekstreleri → gerçek yükleme yolu → golden org → konuk klonu.

El yazması sonuç yok: ekstreler `ekstreleri_yukle` ile sayfanın kapısından (`dosyalari_ekle`) ve worker'dan geçer;
bekletilen satırlar, bakiye kanıtı ve nakit radarı sistemin hesabıdır. Testler bu hesabı kilitler (sabit tohum =
sabit rakam) ve klonun aynı rakamı taşıdığını, konukların birbirini görmediğini, golden eksikken açık hata
döndüğünü doğrular.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import func, select

import app.database as database
from app.config import get_settings
from app.core import clock
from app.models.analysis_job import AnalysisJob, JobStatus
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

_BUGUN = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)   # ekstreler 30 Kasım'da biter: bakiye 2 günlük, güncel
ANCHOR = date(2026, 12, 2)


def _uretec():
    from app.services import demo_ornek_ekstre

    return demo_ornek_ekstre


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
    ilk, ikinci = uretec.uret(), uretec.uret()
    assert set(ilk) == set(NAKIT_DOSYALARI)
    for ad, icerik in ilk.items():
        assert (ORNEK_KLASOR / ad).read_bytes() == icerik.encode("utf-8"), ad
    assert ilk == ikinci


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

FIGUR_2_ARALIK = ("2026-12-01", 307_395_00)
FIGUR_USD = [("USD", 193_518_00)]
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
    assert sayim == BEKLEYEN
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


def test_the_generator_cli_writes_the_same_bytes(tmp_path):
    """`scripts/ornek_ekstre_uret.py` yalnızca ince bir sarmalayıcıdır; mantık app/ altındaki modüldedir."""
    betik = Path(__file__).resolve().parents[1] / "scripts" / "ornek_ekstre_uret.py"
    subprocess.run([sys.executable, str(betik), "--cikti", str(tmp_path)], check=True, capture_output=True)
    for ad in NAKIT_DOSYALARI:
        assert (tmp_path / ad).read_bytes() == (ORNEK_KLASOR / ad).read_bytes()


# ── çalışma tarihine göre ekstre: bayatlama, yenileme, saat sabitleme ───────────────────────────


def _son_is_gunu(g: date) -> date:
    """Ekstrenin son satırı bitişin kendisine ya da ondan önceki son iş gününe düşer."""
    from datetime import timedelta

    while g.weekday() >= 5:
        g -= timedelta(days=1)
    return g


def _gun(g: date) -> datetime:
    return datetime(g.year, g.month, g.day, 10, 0, tzinfo=UTC)


async def _golden_org_id(c) -> str:
    from app.models.organization import Organization
    from app.services.demo_template import GOLDEN_SLUG

    async with c._maker() as db:
        return str((await db.execute(select(Organization.id).where(Organization.slug == GOLDEN_SLUG))).scalar_one())


async def _prefill_gibi(c, org_id: str) -> dict:
    """`demo_prefill`'in ekstre adımı: son gün = İstanbul iş gününün dünü."""
    from datetime import timedelta

    async with c._maker() as db:
        ozet = await ekstreleri_yukle(db, org_id, bitis=clock.business_today() - timedelta(days=1))
    await arka_plan_bitsin()
    return ozet


async def _radar_bugun(c, org_id: str):
    async with c._maker() as db:
        return await compute_cash_radar(db, org_id, anchor_date=clock.business_today())


def test_the_generator_is_deterministic_for_one_end_date_and_moves_with_it():
    uretec = _uretec()
    d = date(2026, 12, 1)
    ayni_1, ayni_2, sonraki = uretec.uret(d), uretec.uret(d), uretec.uret(date(2027, 1, 1))
    assert ayni_1 == ayni_2
    assert ayni_1 != sonraki
    assert "01.12.2026" in ayni_1[uretec.DOSYA_TRY].splitlines()[1]      # "Dönem: 01.09.2026 - 01.12.2026"


async def test_figures_for_a_pinned_date_are_fixed(ortam):
    """Saat 2 Aralık 2026'ya sabit: ekstreler 1 Aralık'ta biter, rakam sabit tohumdan çıkar."""
    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    ozet = await _prefill_gibi(ortam, org_id)
    radar = await _radar_bugun(ortam, org_id)
    assert ozet["bekleyen_kayit"] == 4
    assert radar.opening_cash is not None
    assert (radar.starting_cash_as_of, radar.starting_cash_cents) == FIGUR_2_ARALIK
    assert [(b["currency"], b["balance_cents"]) for b in radar.other_currency_balances] == FIGUR_USD
    assert radar.opening_cash.age_days == 1 and not radar.opening_cash.stale


async def test_prefill_on_day_d_and_on_d_plus_30_both_give_a_radar_that_is_not_stale(ortam):
    from datetime import timedelta

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    for gun in (date(2026, 12, 2), date(2026, 12, 2) + timedelta(days=30)):
        with clock.pinned(_gun(gun)):
            await _prefill_gibi(ortam, org_id)          # ikincisi eskiyi (bayat) yeniler
            radar = await _radar_bugun(ortam, org_id)
            assert radar.opening_cash is not None and not radar.opening_cash.stale, gun
            assert radar.starting_cash_as_of == _son_is_gunu(gun - timedelta(days=1)).isoformat()
            assert radar.runway["status"] == "computed"
            async with ortam._maker() as db:
                assert (await db.execute(select(func.count()).select_from(AnalysisJob).where(
                    AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalar_one() == 2     # eskiler birikmez


async def test_a_golden_older_than_the_threshold_is_refreshed_and_a_fresh_one_is_left_alone(ortam):
    from datetime import timedelta

    from app.services.demo_nakit import golden_yenile_gerekirse, yenileme_esigi_gun

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)                       # 2 Aralık: ekstreler 1 Aralık'ta biter
    assert yenileme_esigi_gun() < get_settings().radar_balance_stale_after_days
    async with ortam._maker() as db:
        eski = set((await db.execute(select(AnalysisJob.id).where(AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars())
    esik = yenileme_esigi_gun()
    with clock.pinned(_gun(date(2026, 12, 1) + timedelta(days=esik))):          # tam eşikte: henüz taze
        async with ortam._maker() as db:
            assert await golden_yenile_gerekirse(db, clock.business_today()) == "taze"
    bugun = date(2026, 12, 1) + timedelta(days=esik + 1)
    with clock.pinned(_gun(bugun)):                                             # eşiği aştı: yenilenir
        async with ortam._maker() as db:
            assert await golden_yenile_gerekirse(db, bugun) == "yenilendi"
        await arka_plan_bitsin()
        async with ortam._maker() as db:
            yeni = set((await db.execute(select(AnalysisJob.id).where(AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars())
            sayi = (await db.execute(select(func.count()).select_from(HeldTransaction).where(HeldTransaction.org_id == org_id))).scalar_one()
        assert len(yeni) == 2 and yeni.isdisjoint(eski)
        assert sayi == 4                                                        # eski sorular gitti, yenileri geldi: çiftlenmedi
        radar = await _radar_bugun(ortam, org_id)
        assert radar.opening_cash is not None and not radar.opening_cash.stale
        assert radar.starting_cash_as_of == _son_is_gunu(bugun - timedelta(days=1)).isoformat()


async def test_the_scheduler_job_refreshes_only_in_demo_mode(ortam, monkeypatch):
    from datetime import timedelta

    from app.scheduler import _demo_golden_refresh

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    uzak = date(2026, 12, 20)
    with clock.pinned(_gun(uzak)):
        monkeypatch.setattr(get_settings(), "demo_mode", False)
        await _demo_golden_refresh()                                            # demo_mode kapalı: dokunmaz
        assert (await _radar_bugun(ortam, org_id)).starting_cash_as_of == "2026-12-01"
        monkeypatch.setattr(get_settings(), "demo_mode", True)
        await _demo_golden_refresh()
        await arka_plan_bitsin()
        assert (await _radar_bugun(ortam, org_id)).starting_cash_as_of == _son_is_gunu(uzak - timedelta(days=1)).isoformat()


async def test_a_failed_refresh_keeps_serving_the_old_golden_and_the_preflight_warns(ortam, monkeypatch):
    from datetime import timedelta

    import app.services.demo_nakit as nakit
    from app.core.preflight import _golden_warning

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    async with ortam._maker() as db:
        eski = set((await db.execute(select(AnalysisJob.id).where(AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars())
    onceki = (await _radar_bugun(ortam, org_id)).starting_cash_cents

    gercek, cagri = nakit._yukle, {"n": 0}

    async def ikincide_dus(*a, **k):
        cagri["n"] += 1
        if cagri["n"] == 2:                       # TL yüklendi, USD düşer: yenileme yarıda kalır
            raise nakit.NakitYuklemeHatasi("deneme: USD ekstresi alınamadı")
        return await gercek(*a, **k)

    monkeypatch.setattr(nakit, "_yukle", ikincide_dus)
    bugun = date(2026, 12, 1) + timedelta(days=get_settings().radar_balance_stale_after_days + 3)
    with clock.pinned(_gun(bugun)):
        async with ortam._maker() as db:
            try:
                await nakit.golden_yenile_gerekirse(db, bugun)
                raise AssertionError("yenileme düşmeliydi")
            except nakit.NakitYuklemeHatasi:
                pass
        async with ortam._maker() as db:
            kalan = set((await db.execute(select(AnalysisJob.id).where(AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars())
            assert kalan == eski                                                # yarım yeniler geri alındı, eski aynen duruyor
            assert (await golden_durumu(db)).nakit_tam
        # Eski golden sunulur (boş org yok); radar bayat etiketiyle, çökmeden.
        g = await _guest(ortam)
        veri = (await ortam.get(f"/api/v1/ledger/cash-radar?anchor_date={bugun.isoformat()}", headers=_auth(g))).json()["data"]
        assert veri["starting_cash_cents"] == onceki
        assert veri["opening_cash"]["stale"] is True and veri["opening_cash"]["basis"] != "known"
        assert "demo_golden_stale" in await _golden_warning()


async def test_a_stale_golden_renders_with_the_stale_label_and_does_not_crash(ortam):
    """Fixture 30 Kasım'da biter; 20 Aralık'ta radar bakiyeyi "son bilinen" diye etiketler, rakamı silmez."""
    org_id = await _golden_with_statements(ortam)
    async with ortam._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=date(2026, 12, 20))
    oc = radar.opening_cash
    assert oc is not None and oc.stale and oc.age_days == 20 and oc.balance_cents == 399_648_00
    assert oc.basis == "assumed" and oc.basis_note
    assert radar.starting_cash_cents == 399_648_00


async def test_the_guest_image_has_the_generator_inside_app():
    """Zamanlayıcı imajda koşar; imajda yalnızca `app/` vardır (scripts/ ve demo/ yok): üretici app/ altında olmalı."""
    import app.services.demo_ornek_ekstre as mod

    assert "/app/services/" in Path(mod.__file__).as_posix()


# ── 24 saatlik temizlik: her dosya adı ve konuğun kimliği ────────────────────────────────────────


async def test_the_ttl_purge_removes_every_guest_upload_and_the_guest_identity(ortam):
    from datetime import timedelta

    from app.models.organization import Organization
    from app.models.user import User
    from app.scheduler import _purge_expired_guests

    await _golden_with_statements(ortam)
    g = await _guest(ortam)
    org = g["user"]["org_id"]
    from app.models.analysis_job import JobStatus

    async with ortam._maker() as db:
        for ad in ("benim_dosyam.csv", "ekstre-2026.xlsx"):          # konuğun kendi yüklediği, demo adı taşımayan dosyalar
            j = AnalysisJob(status=JobStatus.COMPLETED, filename=ad, file_path=f"x-{ad}", file_type="csv", org_id=org, user_id=None)
            db.add(j)
            await db.flush()
            db.add(HeldTransaction(job_id=j.id, org_id=org, row_key=ad, status="pending", payload={"hold_reasons": ["amount_zero"]}))
        o = await db.get(Organization, org)
        o.created_at = datetime.now(UTC) - timedelta(hours=25)
        await db.commit()
        assert await _purge_expired_guests(db, ttl_hours=24) == 1
    async with ortam._maker() as db:
        assert (await db.execute(select(func.count()).select_from(AnalysisJob).where(AnalysisJob.org_id == org))).scalar_one() == 0
        assert (await db.execute(select(func.count()).select_from(HeldTransaction).where(HeldTransaction.org_id == org))).scalar_one() == 0
        assert await db.get(Organization, org) is None
        assert (await db.execute(select(func.count()).select_from(User).where(User.org_id == org))).scalar_one() == 0
        assert (await golden_durumu(db)).nakit_tam                    # golden'a dokunulmadı


async def test_the_identity_purge_never_touches_a_real_organisation(ortam):
    from app.api.org import _regional_defaults
    from app.models.organization import Organization
    from app.services.demo_template import purge_konuk_kimligi

    async with ortam._maker() as db:
        db.add(Organization(name="Gerçek AŞ", slug="demo-0123456789ab", **_regional_defaults("TR")))   # slug taklidi, konuk değil
        await db.commit()
        org = (await db.execute(select(Organization.id).where(Organization.slug == "demo-0123456789ab"))).scalar_one()
        assert await purge_konuk_kimligi(db, str(org)) == {"users": 0, "orgs": 0}
        assert await db.get(Organization, org) is not None


# ── /demo/guest hız sınırı ───────────────────────────────────────────────────────────────────────


async def test_demo_guest_is_rate_limited_per_ip_with_a_plain_turkish_message(ortam, monkeypatch):
    from app.middleware import rate_limit

    rate_limit._counters.clear()
    await _golden_with_statements(ortam)
    for _ in range(5):
        assert (await ortam.post("/api/v1/demo/guest")).status_code == 201
    r = await ortam.post("/api/v1/demo/guest")
    assert r.status_code == 429
    assert "bir dakika sonra" in r.json()["error"]
    rate_limit._counters.clear()


# ── yenileme kilidi, takas tutarlılığı, temizlik döngüsü ─────────────────────────────────────────


async def test_a_taken_refresh_lock_skips_the_run(ortam):
    from datetime import timedelta

    from app.core.distributed_lock import distributed_lock
    from app.services.demo_nakit import YENILEME_KILIDI, golden_yenile_gerekirse

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    bayat = date(2026, 12, 1) + timedelta(days=20)
    with clock.pinned(_gun(bayat)):
        async with distributed_lock(YENILEME_KILIDI, ttl_seconds=60):             # başka bir süreç yeniliyor
            async with ortam._maker() as db:
                assert await golden_yenile_gerekirse(db, bayat) == "kilitli"
        assert (await _radar_bugun(ortam, org_id)).starting_cash_as_of == "2026-12-01"   # dokunulmadı


async def test_a_clone_during_a_refresh_sees_one_consistent_generation(ortam, monkeypatch):
    """TL'nin yenisi tamamlanmış, USD'nin eskisi duruyorken konuk açılırsa ikisi de ESKİ nesilden gelir."""
    from datetime import timedelta

    import app.services.demo_nakit as nakit

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    eski_radar = await _radar_bugun(ortam, org_id)
    gercek, goruldu = nakit._yukle, {}

    async def yukle_ve_konuk_ac(*a, **k):
        sonuc = await gercek(*a, **k)
        if not goruldu:                                     # birinci (TL) yeni iş tamam, ikincisi daha yok
            g = await _guest(ortam)
            async with ortam._maker() as db:
                isler = (await db.execute(select(AnalysisJob).where(
                    AnalysisJob.org_id == g["user"]["org_id"], AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars().all()
            goruldu["radar"] = await _radar_konuk(ortam, g)
            goruldu["isler"] = {j.filename: (j.result_metadata or {}).get(nakit.YENILEME_ISARETI) for j in isler}
        return sonuc

    monkeypatch.setattr(nakit, "_yukle", yukle_ve_konuk_ac)
    bugun = date(2026, 12, 1) + timedelta(days=get_settings().radar_balance_stale_after_days + 3)
    with clock.pinned(_gun(bugun)):
        async with ortam._maker() as db:
            assert await nakit.golden_yenile_gerekirse(db, bugun) == "yenilendi"
    assert set(goruldu["isler"]) == set(NAKIT_DOSYALARI) and not any(goruldu["isler"].values())
    assert goruldu["radar"]["starting_cash_as_of"] == eski_radar.starting_cash_as_of == "2026-12-01"
    assert goruldu["radar"]["starting_cash_cents"] == eski_radar.starting_cash_cents
    assert [(b["currency"], b["balance_cents"]) for b in goruldu["radar"]["other_currency_balances"]] == FIGUR_USD
    # Takastan sonra golden yeni nesildedir ve işaret kalkmıştır.
    async with ortam._maker() as db:
        assert not any((j.result_metadata or {}).get(nakit.YENILEME_ISARETI) for j in (await db.execute(
            select(AnalysisJob).where(AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars())


async def test_a_clone_between_the_new_job_completing_and_the_swap_sees_only_the_old_generation(ortam, monkeypatch):
    """Pencere: yeni TL işi COMPLETED olmuş, takas daha yok. Konuk bu anda açılırsa iki ekstre de ESKİ nesilden gelir
    (işaret iş oluşturulurken yazılır; tamamlandıktan sonra yazılsaydı konuk yeni TL + eski USD alırdı)."""
    from datetime import timedelta

    import app.services.demo_nakit as nakit

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    eski_radar = await _radar_bugun(ortam, org_id)
    gercek, goruldu = nakit.demo_onayi, {}

    async def onay_sonrasi_konuk_ac(db, job_id):
        if not goruldu:                         # analiz bitti (TL iş COMPLETED), `_yukle` henüz dönmedi
            async with ortam._maker() as s:
                goruldu["durum"] = (await s.get(AnalysisJob, job_id)).status
            g = await _guest(ortam)
            goruldu["radar"] = await _radar_konuk(ortam, g)
        return await gercek(db, job_id)

    monkeypatch.setattr(nakit, "demo_onayi", onay_sonrasi_konuk_ac)
    bugun = date(2026, 12, 1) + timedelta(days=get_settings().radar_balance_stale_after_days + 3)
    with clock.pinned(_gun(bugun)):
        async with ortam._maker() as db:
            assert await nakit.golden_yenile_gerekirse(db, bugun) == "yenilendi"
    assert goruldu["durum"] == JobStatus.COMPLETED
    assert goruldu["radar"]["starting_cash_as_of"] == eski_radar.starting_cash_as_of == "2026-12-01"
    assert goruldu["radar"]["starting_cash_cents"] == eski_radar.starting_cash_cents
    assert [(b["currency"], b["balance_cents"]) for b in goruldu["radar"]["other_currency_balances"]] == FIGUR_USD


async def test_a_swap_lock_timeout_reattaches_the_old_held_rows_and_keeps_the_old_golden(ortam, monkeypatch):
    from contextlib import asynccontextmanager
    from datetime import timedelta

    import app.core.distributed_lock as dl
    import app.services.demo_nakit as nakit
    from app.models.held_transaction import HeldTransaction

    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    async with ortam._maker() as db:
        once = (await db.execute(select(HeldTransaction.id).where(HeldTransaction.org_id == org_id))).scalars().all()
    gercek = dl.distributed_lock

    @asynccontextmanager
    async def kilit(ad, **k):
        if ad == nakit.TAKAS_KILIDI:
            raise dl.LockAcquisitionError(ad)
        async with gercek(ad, **k):
            yield

    monkeypatch.setattr(dl, "distributed_lock", kilit)
    bugun = date(2026, 12, 1) + timedelta(days=get_settings().radar_balance_stale_after_days + 3)
    with clock.pinned(_gun(bugun)):
        async with ortam._maker() as db:
            with pytest.raises(dl.LockAcquisitionError):
                await nakit.ekstreleri_yukle(db, org_id, bitis=bugun - timedelta(days=1))
    async with ortam._maker() as db:
        sonra = (await db.execute(select(HeldTransaction.id).where(HeldTransaction.org_id == org_id))).scalars().all()
    assert sorted(sonra) == sorted(once) and once                 # eski satırlar org'a bağlı kaldı
    assert (await _radar_bugun(ortam, org_id)).starting_cash_as_of == "2026-12-01"


async def _radar_konuk(c, g: dict) -> dict:
    anchor = clock.business_today().isoformat()
    r = await c.get(f"/api/v1/ledger/cash-radar?anchor_date={anchor}", headers=_auth(g))
    assert r.status_code == 200, r.text
    return r.json()["data"]


async def test_one_failing_guest_purge_does_not_stop_the_others(ortam, monkeypatch):
    from datetime import timedelta

    import app.services.demo_template as tpl
    from app.models.organization import Organization
    from app.scheduler import _purge_expired_guests

    await _golden_with_statements(ortam)
    a, b, c = await _guest(ortam), await _guest(ortam), await _guest(ortam)
    orgs = [x["user"]["org_id"] for x in (a, b, c)]
    async with ortam._maker() as db:
        for o in orgs:
            (await db.get(Organization, o)).created_at = datetime.now(UTC) - timedelta(hours=25)
        await db.commit()
    gercek = tpl.purge_demo_workspace

    async def bozuk(db, org_id):
        if org_id == orgs[1]:
            raise RuntimeError("deneme hatası")
        return await gercek(db, org_id)

    monkeypatch.setattr(tpl, "purge_demo_workspace", bozuk)
    async with ortam._maker() as db:
        assert await _purge_expired_guests(db, ttl_hours=24) == 2
    async with ortam._maker() as db:
        kalan = [o for o in orgs if await db.get(Organization, o) is not None]
    assert kalan == [orgs[1]]                                # yalnızca bozulan kaldı, diğerleri temizlendi
