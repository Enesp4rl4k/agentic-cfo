"""Aynı belge yeniden yüklenince önceki okumanın gelir saydığı devir/toplam satırı rakamlarda kalmaz (inceleme #326, S5).

Önceki okuma, şüpheli satır sorusu olmayan sürümün yaptığıdır: "Önceki Ekstre Bakiyesi 100.000,00" gelir diye deftere yazılmış. Rakamlar
elle: gerçek giriş 12.500,00 + 3.480,50 + 1.000,00 = 16.980,50; gerçek çıkış 7.500,00 + 250,00 = 7.750,00.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select

from app.models.canonical_transaction import CanonicalTransaction
from app.models.decision import Decision, DecisionKind
from app.models.held_transaction import HeldTransaction
from app.services.ledger import append_job, backfill
from tests.test_devir_yaniti_kanit import (  # noqa: F401 - fixtures
    UNDO,
    _yanitla,
    _yukle,
    client,
    env,
)
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401 - fixture
from tests.test_mutabakat_bekleyen_satir import HAREKET, TOPLAMLAR, dosya

DEVIR = "01.03.2026;Önceki Ekstre Bakiyesi;100.000,00;"
GERCEK, YANLIS, CIKIS = 1_698_050, 11_698_050, 775_000
pytestmark = pytest.mark.real_currency


def _metin(*satirlar: str) -> str:
    return dosya(*satirlar, acilis=False).decode("utf-8-sig")


async def _defter(c: Any, org_id: str) -> tuple[int, int]:
    """Defterde sayılan giriş ve çıkış (kuruş)."""
    async with c._maker() as db:
        rows = (await db.execute(select(CanonicalTransaction).where(
            CanonicalTransaction.org_id == org_id, CanonicalTransaction.ledger_status == "active"))).scalars().all()
    return tuple(sum(r.amount_cents for r in rows if r.direction == y) for y in ("income", "expense"))  # type: ignore[return-value]


async def _eski_okumayla_yukle(env: Any, metin: str, monkeypatch: pytest.MonkeyPatch) -> str:  # noqa: F811
    """Şüpheli satırların sorulmadığı sürümle okunmuş yükleme."""
    with monkeypatch.context() as m:
        m.setattr("app.services.ingest.supheli_satir.supheli_satirlar", lambda rows: (set(), {}))
        return await _yukle(env, metin)


async def _bekleyen(c: Any, job_id: str) -> list[HeldTransaction]:
    async with c._maker() as db:
        return list((await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars())


async def _kararlar(c: Any, org_id: str) -> list[Decision]:
    async with c._maker() as db:
        return list((await db.execute(select(Decision).where(
            Decision.org_id == org_id, Decision.kind == DecisionKind.EARLIER_READING.value).order_by(Decision.decided_at))).scalars())


async def _meta(c: Any, job_id: str) -> dict[str, Any]:
    from app.models.analysis_job import AnalysisJob

    async with c._maker() as db:
        job = await db.get(AnalysisJob, job_id)
        return dict((job.result_metadata or {}).get("ledger", {}))


async def test_onceki_okumanin_gelir_saydigi_devir_satiri_yeniden_yuklemede_rakamlardan_cikar(env, monkeypatch) -> None:  # noqa: F811
    c, _, org_id, _ = env
    metin = _metin(DEVIR, *HAREKET)
    eski = await _eski_okumayla_yukle(env, metin, monkeypatch)
    assert await _defter(c, org_id) == (YANLIS, CIKIS)          # önceki okuma devri gelir saymış
    yeni = await _yukle(env, metin)
    (soru,) = await _bekleyen(c, yeni)
    assert soru.payload["hold_reasons"] == ["opening_or_deposit"]
    assert await _defter(c, org_id) == (GERCEK, CIKIS)

    # Silinmedi: satır duruyor, sayılmıyor; kim, neden, önce/sonra kayıtlı.
    async with c._maker() as db:
        (row,) = (await db.execute(select(CanonicalTransaction).where(CanonicalTransaction.amount_cents == 10_000_000))).scalars()
    assert (row.ledger_status, row.source_job_id) == ("excluded", eski)
    (karar,) = await _kararlar(c, org_id)
    assert (karar.outcome, karar.decided_via, karar.target_id) == ("set_aside", "system", row.id)
    assert (karar.before["ledger_status"], karar.after["ledger_status"], karar.before["amount_cents"]) == ("active", "excluded", 10_000_000)
    assert (await _meta(c, yeni))["eski_okuma_ayrilan"] == 1

    # Bir kez daha eklemek ya da defteri baştan geçirmek sonucu değiştirmez.
    async with c._maker() as db:
        await append_job(db, yeni)
        await backfill(db)
    assert await _defter(c, org_id) == (GERCEK, CIKIS) and len(await _kararlar(c, org_id)) == 1
    assert (await _meta(c, yeni))["eski_okuma_ayrilan"] == 1


async def test_toplam_satirlari_da_cikar(env, monkeypatch) -> None:  # noqa: F811
    c, _, org_id, _ = env
    metin = _metin(*HAREKET, *TOPLAMLAR)
    await _eski_okumayla_yukle(env, metin, monkeypatch)
    assert await _defter(c, org_id) == (2 * GERCEK, 2 * CIKIS)
    await _yukle(env, metin)
    assert await _defter(c, org_id) == (GERCEK, CIKIS)


async def test_gercek_hareket_yaniti_satiri_geri_getirir_geri_alinca_yine_bekler(env, monkeypatch) -> None:  # noqa: F811
    c, headers, org_id, user_id = env
    metin = _metin(DEVIR, *HAREKET)
    await _eski_okumayla_yukle(env, metin, monkeypatch)
    yeni = await _yukle(env, metin)
    (soru,) = await _bekleyen(c, yeni)
    assert (await _yanitla(c, org_id, user_id, soru.id, release=True))["resolved"] == 1
    assert await _defter(c, org_id) == (YANLIS, CIKIS)          # bir kez sayılır, iki kez değil
    assert [k.outcome for k in await _kararlar(c, org_id)] == ["set_aside", "restored"]

    async with c._maker() as db:
        yanit = (await db.execute(select(Decision.id).where(
            Decision.kind == DecisionKind.HELD_ROW_RESOLUTION.value, Decision.target_id == soru.id))).scalar_one()
    res = await c.post(UNDO, headers=headers, json={"decision_id": yanit})
    assert res.status_code == 200, res.text
    assert await _defter(c, org_id) == (GERCEK, CIKIS)


async def test_devir_yaniti_satiri_disarida_birakir_ve_ucuncu_yukleme_de(env, monkeypatch) -> None:  # noqa: F811
    c, _, org_id, user_id = env
    metin = _metin(DEVIR, *HAREKET)
    await _eski_okumayla_yukle(env, metin, monkeypatch)
    yeni = await _yukle(env, metin)
    (soru,) = await _bekleyen(c, yeni)
    await _yanitla(c, org_id, user_id, soru.id, release=False)
    assert await _defter(c, org_id) == (GERCEK, CIKIS)
    await _yukle(env, metin)
    assert await _defter(c, org_id) == (GERCEK, CIKIS)


async def test_kisi_onceden_gercek_hareket_demisse_kaydina_dokunulmaz(env, monkeypatch) -> None:  # noqa: F811
    c, _, org_id, user_id = env
    metin = _metin(DEVIR, *HAREKET)
    ilk = await _yukle(env, metin)
    (soru,) = await _bekleyen(c, ilk)
    await _yanitla(c, org_id, user_id, soru.id, release=True)
    assert await _defter(c, org_id) == (YANLIS, CIKIS)
    await _yukle(env, metin)
    assert await _defter(c, org_id) == (YANLIS, CIKIS) and await _kararlar(c, org_id) == []


async def test_kapali_aydaki_kayit_degismez_ve_soylenir(env, monkeypatch) -> None:  # noqa: F811
    from app.models.donem_kilidi import DonemKilidi

    c, _, org_id, user_id = env
    metin = _metin(DEVIR, *HAREKET)
    await _eski_okumayla_yukle(env, metin, monkeypatch)
    async with c._maker() as db:
        db.add(DonemKilidi(org_id=org_id, donem="2026-03", kilitleyen_user_id=user_id))
        await db.commit()
    yeni = await _yukle(env, metin)
    assert await _defter(c, org_id) == (YANLIS, CIKIS)
    assert (await _meta(c, yeni))["eski_okuma_kalan"] == 1


async def test_baska_belgenin_ayni_satirina_dokunulmaz(env, monkeypatch) -> None:  # noqa: F811
    """İlk dosyada bu dosyada olmayan hareketler var: aynı belge değil, kaydı bu okuma geçersiz kılamaz."""
    c, _, org_id, _ = env
    await _eski_okumayla_yukle(env, _metin(DEVIR, *HAREKET, "24.03.2026;KURGU BAŞKA;77,00;"), monkeypatch)
    await _yukle(env, _metin(DEVIR, *HAREKET))
    assert (await _defter(c, org_id))[0] == YANLIS + 7_700


async def test_ayni_dosyanin_onceki_okumasi_fazladan_satir_yazmissa_da_ayni_belgedir(env, monkeypatch) -> None:  # noqa: F811
    """Önceki okuma, bugün atlanan bir satırı da yazmış: satırlar örtüşmez ama dosya bayt bayt aynıdır."""
    c, _, org_id, _ = env
    metin = _metin(DEVIR, *HAREKET)
    eski = await _eski_okumayla_yukle(env, metin, monkeypatch)
    async with c._maker() as db:
        db.add(CanonicalTransaction(
            org_id=org_id, source_type="fingerprint", source_record_id="fp:kurgu#1", source_job_id=eski, amount_cents=100,
            transaction_date=datetime(2026, 3, 31, tzinfo=UTC), currency="TRY", direction="income", description="KURGU SAYFA TOPLAMI"))
        await db.commit()
    await _yukle(env, metin)
    assert await _defter(c, org_id) == (GERCEK + 100, CIKIS)


async def test_ay_kapandiktan_sonra_gercek_denirse_kapali_ay_degismez(env, monkeypatch) -> None:  # noqa: F811
    from app.models.donem_kilidi import DonemKilidi

    c, _, org_id, user_id = env
    metin = _metin(DEVIR, *HAREKET)
    await _eski_okumayla_yukle(env, metin, monkeypatch)
    yeni = await _yukle(env, metin)
    async with c._maker() as db:
        db.add(DonemKilidi(org_id=org_id, donem="2026-03", kilitleyen_user_id=user_id))
        await db.commit()
    (soru,) = await _bekleyen(c, yeni)
    await _yanitla(c, org_id, user_id, soru.id, release=True)
    async with c._maker() as db:
        (row,) = (await db.execute(select(CanonicalTransaction).where(CanonicalTransaction.amount_cents == 10_000_000))).scalars()
    assert (row.ledger_status, row.transaction_date.strftime("%Y-%m"), row.asil_donem) == ("active", "2026-04", "2026-03")
