"""Demo golden yenilemesinin düşme/kilit zaman aşımı kurtarması (bkz. `test_demo_nakit.py` için ortak yardımcılar)."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select

import app.core.distributed_lock as dl
import app.database as database
import app.services.demo_nakit as nakit
from app.config import get_settings
from app.core import clock
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.held_transaction import HeldTransaction
from app.services.bank_accounts import proven_balances
from app.services.demo_nakit import NAKIT_DOSYALARI
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi
from tests.golden_seed import _seed_golden
from tests.test_demo_nakit import (
    FIGUR_USD,
    _golden_org_id,
    _guest,
    _gun,
    _prefill_gibi,
    _radar_bugun,
    _radar_konuk,
)


@pytest_asyncio.fixture
async def ortam(monkeypatch, tmp_path) -> AsyncIterator:
    """`test_demo_nakit.ortam`'ın aynısı (saat: 2 Aralık)."""
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path))
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: c._maker)
        monkeypatch.setattr(database, "session_factory", lambda: c._maker)
        monkeypatch.setattr(database, "engine", lambda: None)
        with clock.pinned(datetime(2026, 12, 2, 10, 0, tzinfo=UTC)):
            yield c
            await arka_plan_bitsin()


def _dosyalar() -> set[str]:
    """Yüklenen ekstre dosyaları (rapor çıktıları `reports/` altındadır ve bu temizliğin konusu değildir)."""
    from pathlib import Path

    kok = Path(get_settings().storage_local_path)
    return {str(p) for p in kok.rglob("*") if p.is_file() and "reports" not in p.relative_to(kok).parts}


async def _statement_jobs(c, org_id: str) -> list[AnalysisJob]:
    async with c._maker() as db:
        return list((await db.execute(select(AnalysisJob).where(
            AnalysisJob.org_id == org_id, AnalysisJob.filename.in_(NAKIT_DOSYALARI)))).scalars())


class _SurecOldu(BaseException):
    """`except Exception` temizliğini atlar: süreç yenileme ortasında öldü."""


async def test_a_swap_lock_timeout_reattaches_the_old_held_rows_and_keeps_the_old_golden(ortam, monkeypatch):
    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    async with ortam._maker() as db:
        once = (await db.execute(select(HeldTransaction.id).where(HeldTransaction.org_id == org_id))).scalars().all()
    isler_once = {str(j.id) for j in await _statement_jobs(ortam, org_id)}
    dosyalar_once = _dosyalar()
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
    assert {str(j.id) for j in await _statement_jobs(ortam, org_id)} == isler_once    # yarım yeni işler silindi
    assert _dosyalar() == dosyalar_once                                       # onların saklanan dosyaları da


async def test_a_refresh_that_died_midway_is_cleaned_up_by_the_next_run(ortam, monkeypatch):
    """Yenileme ilk yeni iş tamamlandıktan sonra ölür (temizlik çalışmaz). İşaretli iş COMPLETED kalır, eski satırlar
    org'dan ayrık kalır: sonraki koşu bunları temizlemeli, golden'ı "taze" sanmamalı ve tek nesil bırakmalı."""
    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    eski_radar = await _radar_bugun(ortam, org_id)
    eski_isler = {str(j.id) for j in await _statement_jobs(ortam, org_id)}
    async with ortam._maker() as db:
        eski_satirlar = (await db.execute(select(HeldTransaction.id).where(HeldTransaction.org_id == org_id))).scalars().all()
    gercek, cagri = nakit._yukle, []

    async def ikincide_olen(*a, **k):
        cagri.append(1)
        if len(cagri) == 2:
            raise _SurecOldu
        return await gercek(*a, **k)

    monkeypatch.setattr(nakit, "_yukle", ikincide_olen)
    bugun = date(2026, 12, 1) + timedelta(days=get_settings().radar_balance_stale_after_days + 3)
    with clock.pinned(_gun(bugun)):
        async with ortam._maker() as db:
            with pytest.raises(_SurecOldu):
                await nakit.golden_yenile_gerekirse(db, bugun)
        # Ölümün bıraktığı durum: işaretli yeni iş COMPLETED, eski satırlar ayrık.
        kalinti = await _statement_jobs(ortam, org_id)
        yetim = [j for j in kalinti if (j.result_metadata or {}).get(nakit.YENILEME_ISARETI)]
        assert len(yetim) == 1 and yetim[0].status == JobStatus.COMPLETED
        async with ortam._maker() as db:
            assert (await db.execute(select(func.count()).select_from(HeldTransaction).where(
                HeldTransaction.org_id.is_(None)))).scalar_one() > 0
            # İşaretli iş bakiyeye ve tazeliğe girmez.
            assert (await proven_balances(db, org_id))["opening"]["date"][:10] == "2026-12-01"
        # Araya giren konuk yalnız eski nesli görür.
        g = await _guest(ortam)
        radar = await _radar_konuk(ortam, g)
        assert radar["starting_cash_as_of"] == eski_radar.starting_cash_as_of == "2026-12-01"
        assert [(b["currency"], b["balance_cents"]) for b in radar["other_currency_balances"]] == FIGUR_USD

        # İkinci koşu: kalıntıyı temizler, golden hâlâ bayat sayılır ve yenilenir.
        monkeypatch.setattr(nakit, "_yukle", gercek)
        async with ortam._maker() as db:
            assert await nakit.golden_yenile_gerekirse(db, bugun) == "yenilendi"
        await arka_plan_bitsin()

        isler = await _statement_jobs(ortam, org_id)
        assert len(isler) == 2 and {j.filename for j in isler} == set(NAKIT_DOSYALARI)     # tek nesil
        assert not any((j.result_metadata or {}).get(nakit.YENILEME_ISARETI) for j in isler)   # yetim yok
        assert {str(j.id) for j in isler}.isdisjoint(eski_isler | {str(yetim[0].id)})
        async with ortam._maker() as db:
            assert (await db.execute(select(func.count()).select_from(HeldTransaction).where(
                HeldTransaction.org_id.is_(None)))).scalar_one() == 0                       # ayrık satır yok
            sayi = (await db.execute(select(func.count()).select_from(HeldTransaction).where(
                HeldTransaction.org_id == org_id))).scalar_one()
        assert sayi == len(eski_satirlar) == 4
        assert (await _radar_bugun(ortam, org_id)).starting_cash_as_of == (bugun - timedelta(days=1)).isoformat()


async def test_recovery_reattaches_the_old_rows_even_when_no_refresh_is_due(ortam):
    """Ölen koşunun bıraktığı ayrık eski satırlar, golden o an taze görünse bile org'a geri bağlanır."""
    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    isler = [str(j.id) for j in await _statement_jobs(ortam, org_id)]
    async with ortam._maker() as db:
        await nakit._eski_sorulari_ayir(db, isler, org_id=None)
        assert await nakit.golden_yenile_gerekirse(db, clock.business_today()) == "taze"
    async with ortam._maker() as db:
        assert (await db.execute(select(func.count()).select_from(HeldTransaction).where(
            HeldTransaction.org_id == org_id))).scalar_one() == 4


async def test_a_new_job_deleted_before_the_swap_aborts_it_and_keeps_the_old_generation(ortam, monkeypatch):
    """Başka bir sürecin kurtarması bu koşunun işini silerse takas eskiyi silmez, koşu hata verir."""
    await _seed_golden(ortam._maker)
    org_id = await _golden_org_id(ortam)
    await _prefill_gibi(ortam, org_id)
    eski_isler = {str(j.id) for j in await _statement_jobs(ortam, org_id)}
    async with ortam._maker() as db:
        eski_satirlar = sorted((await db.execute(select(HeldTransaction.id).where(HeldTransaction.org_id == org_id))).scalars().all())
    gercek, yeniler = nakit._yukle, []

    async def yukle_sonra_birini_sil(db, org, ad, veri, liste, **k):
        sonuc = await gercek(db, org, ad, veri, liste, **k)
        yeniler.append(sonuc)
        if len(yeniler) == 2:                                # iki yeni iş tamam, takas daha yok
            async with ortam._maker() as baska:
                await nakit._isleri_sil(baska, org, [yeniler[0]])
        return sonuc

    monkeypatch.setattr(nakit, "_yukle", yukle_sonra_birini_sil)
    bugun = date(2026, 12, 1) + timedelta(days=get_settings().radar_balance_stale_after_days + 3)
    with clock.pinned(_gun(bugun)):
        async with ortam._maker() as db:
            with pytest.raises(nakit.NakitYuklemeHatasi):
                await nakit.golden_yenile_gerekirse(db, bugun)
        assert {str(j.id) for j in await _statement_jobs(ortam, org_id)} == eski_isler       # eski nesil tam
        async with ortam._maker() as db:
            assert sorted((await db.execute(select(HeldTransaction.id).where(
                HeldTransaction.org_id == org_id))).scalars().all()) == eski_satirlar
        assert (await _radar_bugun(ortam, org_id)).starting_cash_as_of == "2026-12-01"
