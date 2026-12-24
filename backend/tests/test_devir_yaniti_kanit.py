"""Ekran denemesi, bulgu 4: "bu satır devir bakiyesi" yanıtı kanıt düzeyini düşürmez.

Ekstrenin ilk satırı için "devir bakiyesi mi, gerçek bir giriş mi?" sorulur. "Devir" yanıtı "bu bir hareket değil" der,
"bakiyesi yanlış" demez: satır tutarı 0 olan bir bakiye noktası olarak zincirde kalır. Rakamlar elle yazıldı:
500.000,00 devir; +200.000,00; -50.000,00; +14.818,82 = 664.818,82 (üç bakiye adımı).
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core import clock as _clock
from app.models.analysis_job import AnalysisJob
from app.models.held_transaction import HeldTransaction
from app.services import held_rows
from app.services.bank_balance import assess, read_off_balance
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi, kullanici
from tests.test_balance_reverify import _held_statement, _meta, _radar, _reverifications, _rows
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (shared client fixture)

UNDO = "/api/v1/held-rows/answers/undo"
HEAD = "Tarih;Açıklama;Borç;Alacak;Bakiye\n"
EKSTRE = HEAD + (
    "01.03.2026;Tahsilat Alfa;;500.000,00;500.000,00\n"
    "03.03.2026;Tahsilat Beta;;200.000,00;700.000,00\n"
    "08.03.2026;Odeme Gama;50.000,00;;650.000,00\n"
    "12.03.2026;Tahsilat Delta;;14.818,82;664.818,82\n"
)
SON_BAKIYE = 66_481_882


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest_asyncio.fixture
async def env(ortam, monkeypatch, tmp_path):  # noqa: F811
    from app.config import get_settings
    from app.services.usage_meter import grant_pilot_plan

    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)
    _clock.pin(datetime(2026, 3, 14, 10, 0, tzinfo=UTC))
    c, _ = ortam
    headers, org_id, user_id = await kullanici(c, "devirkanit@example.com")
    async with c._maker() as db:
        await grant_pilot_plan(db, org_id)
        await db.commit()
    res = await c.post("/api/v1/org/base-currency", headers=headers, json={"currency": "TRY"})
    assert res.status_code == 200, res.text
    yield c, headers, org_id, user_id


async def _yukle(env, metin: str) -> str:
    from app.services.ingest import ekle
    from app.services.ingest.recognize import tani
    from app.services.review_continuation import devam_et
    from app.worker import run_cfo_analysis

    client, _, org_id, user_id = env
    veri = metin.encode("utf-8")
    async with client._maker() as db:
        sonuc = await ekle._finansal_ekle(veri, "ekstre.csv", tani(veri, "ekstre.csv"), ekle.Sahip(org_id, user_id), db)
    assert sonuc["durum"] == ekle.EKLENDI, sonuc
    job_id = str(sonuc["job_id"])
    assert (await run_cfo_analysis({}, job_id)).get("ok") is True
    await devam_et(job_id)
    await arka_plan_bitsin()
    return job_id


async def _durum(client, org_id: str, job_id: str) -> tuple[Any, ...]:
    """(kanıt düzeyi, dayanağı, adım sayısı, radarın bakiyesi, radarın dayanağı, ekstrenin açılış bakiyesi)."""
    meta = await _meta(client, job_id)
    radar = await _radar(client, org_id)
    proof = meta["balance_proof"]
    return (
        proof["state"], proof["basis"], proof["steps"], radar.starting_cash_cents,
        radar.opening_cash.basis if radar.opening_cash else None, meta["statement_extent"].get("opening_cents"),
    )


async def _tek_bekleyen(client, job_id: str) -> HeldTransaction:
    async with client._maker() as db:
        (row,) = (await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars()
        return row


async def _yanitla(client, org_id: str, user_id: str, row_id: str, *, release: bool) -> dict[str, Any]:
    async with client._maker() as db:
        return await held_rows.resolve(db, org_id, user_id=user_id, release=release, ids=[row_id])


@pytest.mark.real_currency
async def test_devir_yaniti_ve_geri_alinmasi_kanit_duzeyini_ve_bakiyeyi_degistirmez(env):
    client, headers, org_id, user_id = env
    job_id = await _yukle(env, EKSTRE)
    row = await _tek_bekleyen(client, job_id)
    assert row.payload["hold_reasons"] == ["opening_or_deposit"]
    kanitli = ("verified", "known", 3, SON_BAKIYE, "known")
    assert await _durum(client, org_id, job_id) == (*kanitli, 0)

    out = await _yanitla(client, org_id, user_id, row.id, release=False)
    assert out["resolved"] == 1 and out["balance_proof"] == []
    # The answer says the 500.000 came from before: the statement now opens on it.
    assert await _durum(client, org_id, job_id) == (*kanitli, 50_000_000)
    assert await _reverifications(client, job_id) == []          # no "Kanıtlı -> Varsayıma dayanıyor" line

    async with client._maker() as db:
        from app.models.decision import Decision, DecisionKind

        answer = (await db.execute(
            select(Decision.id).where(Decision.kind == DecisionKind.HELD_ROW_RESOLUTION.value, Decision.target_id == row.id)
        )).scalar_one()
    res = await client.post(UNDO, headers=headers, json={"decision_id": answer})
    assert res.status_code == 200, res.text
    assert await _durum(client, org_id, job_id) == (*kanitli, 0)
    assert await _reverifications(client, job_id) == []


@pytest.mark.real_currency
async def test_gercek_giris_yaniti_eskisi_gibi_davranir(env):
    client, _, org_id, user_id = env
    job_id = await _yukle(env, EKSTRE)
    row = await _tek_bekleyen(client, job_id)
    out = await _yanitla(client, org_id, user_id, row.id, release=True)
    assert out["resolved"] == 1 and out["balance_proof"] == []
    assert await _durum(client, org_id, job_id) == ("verified", "known", 3, SON_BAKIYE, "known", 0)


def _soru(rows: list[dict[str, Any]], reason: str = "opening_or_deposit"):
    """Make the held first row the opening-balance question (or a row held for `reason`)."""
    async def uygula(client, ids: dict[int, str]) -> None:
        async with client._maker() as db:
            h = await db.get(HeldTransaction, ids[0])
            h.payload = {**h.payload, "hold_reasons": [reason]}
            await db.commit()

    return uygula


async def _ilk_satiri_reddet(client, email: str, rows: list[dict[str, Any]], reason: str = "opening_or_deposit"):
    _, org_id, user_id = await kullanici(client, email)
    job_id, ids = await _held_statement(client, org_id, rows, held={0})
    await _soru(rows, reason)(client, ids)
    out = await _yanitla(client, org_id, user_id, ids[0], release=False)
    assert out["resolved"] == 1
    return org_id, job_id


def _bes(ikinci_bakiye: int = 700_00) -> list[dict[str, Any]]:
    """500 devir, then four movements that chain among themselves from `ikinci_bakiye`."""
    b = ikinci_bakiye
    return _rows(
        ("2026-03-01", 500_00, "income", 500_00), ("2026-03-03", 200_00, "income", b),
        ("2026-03-05", 50_00, "expense", b - 50_00), ("2026-03-09", 10_00, "income", b - 40_00),
        ("2026-03-12", 30_00, "expense", b - 70_00),
    )


async def test_bakiyesi_zinciri_tutmayan_devir_satiri_kanit_duzeyini_yukseltmez(client):
    """500 + 200 is not 900: saying "carry-over" does not make that statement proven."""
    org_id, job_id = await _ilk_satiri_reddet(client, "dk-a@example.com", _bes(900_00))
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["basis"]) == ("unverified", None)
    assert (await _radar(client, org_id)).opening_cash is None


@pytest.mark.parametrize("reason", ["opening_or_deposit", "opening_or_withdrawal", "opening_or_movement"])
async def test_her_acilis_sorusunun_devir_yaniti_bakiye_noktasini_tutar(client, reason):
    _, job_id = await _ilk_satiri_reddet(client, "dk-q@example.com", _rows(
        ("2026-03-01", 500_00, None if reason == "opening_or_movement" else "income", 500_00),
        ("2026-03-03", 200_00, "income", 700_00), ("2026-03-05", 50_00, "expense", 650_00),
        ("2026-03-12", 10_00, "income", 660_00),
    ), reason)
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["basis"], proof["steps"]) == ("verified", "known", 3)


async def test_baska_nedenle_reddedilen_satir_yine_zincirden_atilir(client):
    rows = _rows(
        ("2026-03-01", 500_00, "income", 500_00), ("2026-03-03", 200_00, "income", 700_00),
        ("2026-03-05", 50_00, "expense", 650_00), ("2026-03-12", 10_00, "income", 660_00),
    )
    _, job_id = await _ilk_satiri_reddet(client, "dk-c@example.com", rows, "confidence_low")
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["basis"], proof["steps"]) == ("weak", "assumed", 2)


async def test_baska_para_birimindeki_devir_satiri_zincire_karismaz(client):
    rows = _rows(
        ("2026-03-01", 500_00, "income", 500_00), ("2026-03-03", 200_00, "income", 700_00),
        ("2026-03-05", 50_00, "expense", 650_00), ("2026-03-12", 10_00, "income", 660_00),
    )
    rows[0]["currency"] = "USD"
    _, job_id = await _ilk_satiri_reddet(client, "dk-e@example.com", rows)
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["steps"], proof["currency"]) == ("weak", 2, "TRY")


@pytest.mark.real_currency
@pytest.mark.parametrize("devir", [
    "01.03.2026;Devir Bakiye;;500.000,00;500.000,00",     # the amount column repeats the balance
    "01.03.2026;Açılış Bakiyesi;;;500.000,00",            # a balance alone
])
async def test_kendiliginden_atlanan_devir_satirinin_bakiyesi_de_adim_sayilir(env, devir):
    client, _, org_id, _ = env
    job_id = await _yukle(env, HEAD + devir + "\n" + EKSTRE.split("\n", 2)[2])
    assert await _durum(client, org_id, job_id) == ("verified", "known", 3, SON_BAKIYE, "known", 50_000_000)


def test_atlanan_devir_bakiyesi_yalniz_tam_tutuyorsa_adim_sayilir():
    """Three movements are two steps; the skipped carry-over is a third only when its balance is exactly the one before."""
    rows = _rows(("2026-03-03", 200_00, "income", 700_00), ("2026-03-05", 50_00, "expense", 650_00),
                 ("2026-03-12", 10_00, "income", 660_00))

    def adim(bakiye: int, **ek: Any) -> tuple[str, int]:
        out = assess(rows, {"opening_balances": [bakiye], **ek})
        return out["state"], out["steps"]

    assert adim(500_00) == ("verified", 3)
    assert adim(900_00) == ("weak", 2)
    # A reader that could not verify the chain: no extra step, so the verdict is not made worse or better.
    assert adim(500_00, balance_check="unverified") == ("weak", 2)


# ── Yönü yalnız bakiyeden okunan ekstre: bakiye kendi kendinin kanıtı olmaz ──────────────────────────────

ISARETSIZ = "Tarih;Açıklama;Tutar;Bakiye\n01.03.2026;Devir Bakiye;500.000,00;500.000,00\n" + (
    "03.03.2026;Beta;200.000,00;700.000,00\n"
    "08.03.2026;Gama;50.000,00;650.000,00\n"
    "12.03.2026;Delta;14.818,82;664.818,82\n"
)


@pytest.mark.real_currency
@pytest.mark.parametrize(("ek", "adim"), [("", 2), ("13.03.2026;Eta;1.000,00;665.818,82\n", 3)])
async def test_yonu_bakiyeden_okunan_tabloda_atlanan_devir_satiri_kanitli_yapmaz(env, ek, adim):
    """Tek işaretsiz "Tutar" sütunu: giriş/çıkışı yalnız bakiye söylüyor. Hareket sayısı da bunu değiştirmez."""
    client, _, org_id, _ = env
    job_id = await _yukle(env, ISARETSIZ + ek)
    durum = await _durum(client, org_id, job_id)
    assert (durum[0], durum[1], durum[2], durum[4]) == ("weak", "assumed", adim, "assumed")
    assert durum[3] == SON_BAKIYE + (100_000 if ek else 0)


def _metinden_okunan() -> list[dict[str, Any]]:
    """A text statement no parser could place: the first row waits, the reader takes the other directions off the balance."""
    from app.parsers.direction import settle_rows

    rows = _rows(("2026-03-01", 500_00, None, 500_00), ("2026-03-03", 200_00, None, 700_00),
                 ("2026-03-05", 50_00, None, 650_00), ("2026-03-12", 10_00, None, 660_00))
    assert settle_rows(rows, "banka||") is None
    assert [r["type"] for r in rows] == [None, "income", "expense", "income"]
    return rows


async def test_yonu_bakiyeden_okunan_pdf_devir_yanitiyla_kanitli_olmaz(client):
    """Kişi yalnız ilk satırı yanıtladı; öteki satırların yönünü onaylamadı."""
    org_id, job_id = await _ilk_satiri_reddet(client, "dk-p@example.com", _metinden_okunan(), "opening_or_movement")
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["basis"]) == ("weak", "assumed")
    assert (await _radar(client, org_id)).opening_cash.basis == "assumed"


async def test_yonleri_kisi_soylerse_ayni_ekstre_kanitli_olur(client):
    _, org_id, user_id = await kullanici(client, "dk-k@example.com")
    rows = _metinden_okunan()
    job_id, ids = await _held_statement(client, org_id, rows)
    async with client._maker() as db:
        await held_rows.resolve(db, org_id, user_id=user_id, release=True, ids=list(ids.values()), corrections={
            ids[i]: {"type": r["type"] or "income"} for i, r in enumerate(rows)})
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["basis"], proof["steps"]) == ("verified", "known", 3)


def test_tek_isaretli_metin_ekstresinde_bakiyeden_okunan_yon_isaretlenir():
    """Every amount reads "+": the sign says nothing, the balance does. The mark must not stay "sign"."""
    from app.parsers.direction import settle_rows

    rows = [{**r, "direction_basis": "sign"} for r in _rows(
        ("2026-03-01", 0, None, 500_00), ("2026-03-03", 200_00, "income", 700_00),
        ("2026-03-05", 50_00, "income", 650_00))]
    assert settle_rows(rows, "banka||") is None
    assert [(r["type"], read_off_balance(r)) for r in rows[1:]] == [("income", True), ("expense", True)]
    out = assess(rows[1:], {"opening_balances": [500_00]})
    assert (out["basis"], out["steps"]) == ("assumed", 1)      # the skipped carry-over adds no step


def test_bakiyeyi_bazi_satirlarda_yazan_ekstrede_de_bakiyeden_okunan_yon_kanitli_yapmaz():
    rows = _rows(("2026-03-01", 500_00, "income", 500_00), ("2026-03-03", 200_00, "income", 700_00),
                 ("2026-03-05", 50_00, "expense", None), ("2026-03-09", 10_00, "income", 660_00))
    assert assess(rows, None, recheck=True)["basis"] == "known"
    rows[1]["direction_basis"] = "balance"
    assert assess(rows, None, recheck=True)["basis"] == "assumed"


async def test_isaretsiz_eski_zincirde_devir_noktasi_adim_sayilmaz(client):
    """A chain stored before the mark existed cannot say how its directions were read: the level is not raised."""
    _, org_id, user_id = await kullanici(client, "dk-x@example.com")
    rows = _rows(("2026-03-01", 500_00, "income", 500_00), ("2026-03-03", 200_00, "income", 700_00),
                 ("2026-03-05", 50_00, "expense", 650_00), ("2026-03-12", 10_00, "income", 660_00))
    job_id, ids = await _held_statement(client, org_id, rows, held={0})
    await _soru(rows)(client, ids)
    async with client._maker() as db:
        job = await db.get(AnalysisJob, job_id)
        zincir = {k: v for k, v in job.result_metadata["statement_chain"].items() if k == "rows"}
        job.result_metadata = {**job.result_metadata, "statement_chain": zincir}
        await db.commit()
    await _yanitla(client, org_id, user_id, ids[0], release=False)
    proof = (await _meta(client, job_id))["balance_proof"]
    assert (proof["state"], proof["basis"], proof["steps"]) == ("weak", "assumed", 2)


@pytest.mark.real_currency
@pytest.mark.parametrize("devir", ["01.03.2026;Devir Bakiye;;500.000,00;500.000,00", "01.03.2026;Açılış Bakiyesi;;;500.000,00"])
async def test_yeniden_eskiye_sirali_ekstre_ayni_duzeyi_alir(env, devir):
    client, _, org_id, _ = env
    satirlar = EKSTRE.strip().split("\n")[2:]
    job_id = await _yukle(env, HEAD + "\n".join([*reversed(satirlar), devir]) + "\n")
    assert await _durum(client, org_id, job_id) == ("verified", "known", 3, SON_BAKIYE, "known", 50_000_000)


# ── Aynı ilk satırla başlayan ikinci ekstre: soru bir kez sorulur, yanıtı ikisi için de geçerlidir ─────

UZUN = EKSTRE + "13.03.2026;Odeme Eta;4.818,82;;660.000,00\n"
UZUN_BAKIYE = 66_000_000


async def _yanitin_karari(client, row_id: str) -> str:
    from app.models.decision import Decision, DecisionKind

    async with client._maker() as db:
        return (await db.execute(select(Decision.id).where(
            Decision.kind == DecisionKind.HELD_ROW_RESOLUTION.value, Decision.target_id == row_id))).scalar_one()


async def _satirlar(client, job_id: str) -> list[HeldTransaction]:
    async with client._maker() as db:
        return list((await db.execute(select(HeldTransaction).where(HeldTransaction.job_id == job_id))).scalars())


@pytest.mark.real_currency
@pytest.mark.parametrize(("release", "acilis"), [(False, 50_000_000), (True, 0)])
async def test_yanittan_sonra_yuklenen_uzun_ekstre_kanitli_kalir(env, release, acilis):
    client, _, org_id, user_id = env
    ilk = await _yukle(env, EKSTRE)
    await _yanitla(client, org_id, user_id, (await _tek_bekleyen(client, ilk)).id, release=release)
    uzun = await _yukle(env, UZUN)
    assert await _satirlar(client, uzun) == []          # not asked twice
    assert await _durum(client, org_id, uzun) == ("verified", "known", 4, UZUN_BAKIYE, "known", acilis)
    assert (await _radar(client, org_id)).unproven_statements == []


@pytest.mark.real_currency
@pytest.mark.parametrize("once_yanit", [True, False])
async def test_yanit_ve_geri_alma_ayni_satiri_tasiyan_iki_ekstreyi_de_yeniden_okur(env, once_yanit):
    client, headers, org_id, user_id = env
    ilk = await _yukle(env, EKSTRE)
    row = await _tek_bekleyen(client, ilk)
    if once_yanit:
        await _yanitla(client, org_id, user_id, row.id, release=False)
    uzun = await _yukle(env, UZUN)
    if not once_yanit:
        assert await _durum(client, org_id, uzun) == ("verified", "known", 4, UZUN_BAKIYE, "known", 0)
        await _yanitla(client, org_id, user_id, row.id, release=False)
    for job_id, adim in ((ilk, 3), (uzun, 4)):
        assert await _durum(client, org_id, job_id) == ("verified", "known", adim, UZUN_BAKIYE, "known", 50_000_000)

    res = await client.post(UNDO, headers=headers, json={"decision_id": await _yanitin_karari(client, row.id)})
    assert res.status_code == 200, res.text
    for job_id, adim in ((ilk, 3), (uzun, 4)):
        assert await _durum(client, org_id, job_id) == ("verified", "known", adim, UZUN_BAKIYE, "known", 0)


@pytest.mark.real_currency
async def test_baska_bakiyeli_ayni_satirin_yaniti_kullanilmaz(env):
    """Aynı gün, tutar ve açıklama ama başka bakiye: başka bir hesabın satırı. Yanıt oraya taşınmaz, satır bekliyor görünür."""
    client, _, org_id, user_id = env
    ilk = await _yukle(env, EKSTRE)
    await _yanitla(client, org_id, user_id, (await _tek_bekleyen(client, ilk)).id, release=False)
    uzun = await _yukle(env, UZUN)
    async with client._maker() as db:
        from app.services.balance_reverify import reverify

        job = await db.get(AnalysisJob, uzun)
        zincir = job.result_metadata["statement_chain"]
        satirlar = [{**r, "balance_cents": r["balance_cents"] + 100} for r in zincir["rows"]]
        job.result_metadata = {**job.result_metadata, "statement_chain": {**zincir, "rows": satirlar}}
        await db.flush()
        (out,) = await reverify(db, org_id, {uzun: []})
    assert (out["state"], out["reason"]) == ("unverified", "1 satır bekliyor")
