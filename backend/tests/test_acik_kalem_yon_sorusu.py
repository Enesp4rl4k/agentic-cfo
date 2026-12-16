"""Açık fatura listesinde "yön" sorusu: yükle -> bekle -> yanıtla -> kalemler var, yönü sahibin seçtiği.

Sahibin yanıtı bekleyen satırları serbest bırakıyordu ama açık kalem açılmıyordu: `/bu-hafta` "Açık fatura yok" diyordu.
Her fixture'ın soru sorup sormadığı dosyadan ölçülür (sabit liste yok); soru soranlar için iki seçenek de denenir.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.models.analysis_job import AnalysisJob
from app.models.decision import Decision
from app.models.held_transaction import HeldTransaction
from app.models.open_item import OpenItem
from app.models.organization import Organization
from app.models.transaction import Transaction
from app.services.ingest import ekle
from app.services.ingest.recognize import tani
from tests.api_helpers import kullanici
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (paylaşılan istemci fixture'ı)

KLASOR = Path(__file__).resolve().parent / "fixtures" / "acik_kalem"
DOSYALAR = sorted(p.name for p in KLASOR.iterdir())
pytestmark = pytest.mark.real_currency


@pytest_asyncio.fixture
async def env(ortam):  # noqa: F811
    yield ortam


async def yukle(client, tmp_path, monkeypatch, org_id: str, user_id: str, ad: str) -> str:
    """Dosya yükleme sayfasının yoluyla (`ekle._finansal_ekle`) bir iş olur, sonra işçi onu çalıştırır."""
    from app.config import get_settings
    from app.worker import run_cfo_analysis

    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)
    async with client._maker() as db:
        org = await db.get(Organization, org_id)
        org.base_currency, org.base_currency_confirmed_at = "TRY", datetime.now(UTC)
        veri = (KLASOR / ad).read_bytes()
        sonuc = await ekle._finansal_ekle(veri, ad, tani(veri, ad), ekle.Sahip(org_id, user_id), db)
    assert sonuc["durum"] == ekle.EKLENDI, sonuc
    out = await run_cfo_analysis({}, sonuc["job_id"])
    assert out.get("ok") is True, out
    return str(sonuc["job_id"])


async def sorular(client, headers) -> list[dict[str, Any]]:
    return (await client.get("/api/v1/held-rows/file-questions", headers=headers)).json()["data"]["files"]


async def kalemler(client, org_id: str) -> list[OpenItem]:
    async with client._maker() as db:
        return list((await db.execute(select(OpenItem).where(OpenItem.org_id == org_id))).scalars())


async def say(client, model, **where) -> int:
    async with client._maker() as db:
        stmt = select(func.count()).select_from(model)
        for k, v in where.items():
            stmt = stmt.where(getattr(model, k) == v)
        return int((await db.execute(stmt)).scalar() or 0)


async def yanitla(client, headers, job_id: str, soru: dict[str, Any], yanit: str):
    return await client.post("/api/v1/held-rows/file-direction", headers=headers, json={
        "job_id": job_id, "file_key": soru["file_key"], "answer": yanit,
    })


KALEM = {  # tests/test_acik_kalem.py::BEKLENEN: dosyanın kalem sayısı (toplam satırı kalem değildir)
    "rapor_duzeni_1_cari_unvan_tur_alacak_borc.xlsx": 16, "rapor_duzeni_2_tarih_aciklama_tur_gelir_gider.xlsx": 16,
    "v01_baslik_satirli_toplamli_satis_alis.xlsx": 8, "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx": 6,
    "v03_noktalivirgul_cp1254_gelir_gider.csv": 6, "v04_noktalivirgul_cp1254_borc_alacak_bakiye.csv": 5,
    "v05_excel_seri_tarih_b_a.xlsx": 6, "v06_buyuk_harf_baslik_metin_tutar.xlsx": 6,
    "v07_virgullu_utf8_ingilizce_basliklar.csv": 5, "v08_tutar_ve_kalan_birlikte.xlsx": 5,
}
OKUNAN = ("as_read", "inverted", "only_income", "only_expense")


async def sayilar(client, org_id: str) -> dict[str, Any]:
    """Aynı dosyanın bıraktığı her şey: işlem, defter satırı, açık kalem (yöne göre) ve kalem kimlikleri."""
    from app.models.canonical_transaction import CanonicalTransaction

    items = await kalemler(client, org_id)
    async with client._maker() as db:
        defter = list((await db.execute(select(CanonicalTransaction).where(CanonicalTransaction.org_id == org_id))).scalars())
    return {
        "kalem": len(items), "alacak": sum(i.direction == "receivable" for i in items),
        "borc": sum(i.direction == "payable" for i in items), "ids": sorted(i.id for i in items),
        "defter": len(defter), "gelir": sum(c.direction == "income" for c in defter),
    }


async def hazir(env, monkeypatch, ad: str, tag: str):
    """Yükle; soru sorduysa (headers, org, job, soru), sormadıysa None döner."""
    client, tmp_path = env
    headers, org_id, user_id = await kullanici(client, f"{tag}-{ad[:3]}{abs(hash((ad, tag))) % 10**6}@x.com")
    job_id = await yukle(client, tmp_path, monkeypatch, org_id, user_id, ad)
    asked = [q for q in await sorular(client, headers) if q["job_id"] == job_id]
    return headers, org_id, job_id, (asked[0] if asked else None)


@pytest.mark.parametrize("ad", DOSYALAR)
async def test_answering_the_direction_question_opens_the_items_with_the_chosen_direction(env, monkeypatch, ad):
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, ad, "a")
    if soru is None:
        # Soru sormayan dosya (Tür = Gelir/Gider, Satış/Alış): kalemler yüklemede açılır; karşılaştırma ölçüsü.
        assert (await sayilar(client, org_id))["kalem"] == KALEM[ad], ad
        return
    assert (await sayilar(client, org_id))["kalem"] == 0
    assert (await sayilar(client, org_id))["defter"] == 0
    held = await say(client, HeldTransaction, job_id=job_id)
    assert held == KALEM[ad] == soru["rows"]
    secenek = [o for o in soru["options"] if o in OKUNAN]
    assert secenek, soru["options"]
    res = await yanitla(client, headers, job_id, soru, secenek[0])
    assert res.status_code == 200, res.text
    assert res.json()["data"]["resolved"] == held
    first = await sayilar(client, org_id)
    assert first["kalem"] == held                 # her satır bir fatura: hiçbiri kaybolmadı
    assert first["defter"] == held
    assert first["alacak"] + first["borc"] == held
    assert first["gelir"] == first["alacak"]
    async with client._maker() as db:
        job = await db.get(AnalysisJob, job_id)
        assert str(job.status) == "completed"
        assert not job.awaiting_review
        assert {i.status for i in await kalemler_db(db, org_id)} == {"open"}
    assert not [q for q in await sorular(client, headers) if q["job_id"] == job_id]   # soru kapandı


async def kalemler_db(db, org_id: str) -> list[OpenItem]:
    return list((await db.execute(select(OpenItem).where(OpenItem.org_id == org_id))).scalars())


@pytest.mark.parametrize("ad", [a for a in DOSYALAR if a.startswith(("v02", "rapor_duzeni_1", "v05"))])
async def test_the_other_answer_gives_the_mirror_image(env, monkeypatch, ad):
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, ad, "m")
    assert soru is not None, ad
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    okunan = await sayilar(client, org_id)
    headers2, org2, job2, soru2 = await hazir(env, monkeypatch, ad, "n")
    assert (await yanitla(client, headers2, job2, soru2, "inverted")).status_code == 200
    ters = await sayilar(client, org2)
    assert (ters["alacak"], ters["borc"]) == (okunan["borc"], okunan["alacak"])
    assert okunan["alacak"]                                # iki yönde de kalem var: ayna anlamlı
    assert okunan["borc"]


async def test_the_columns_as_read_mean_alacak_is_owed_to_the_company(env, monkeypatch):
    """v02: Yıldız Gıda 12.000 Borç, Kaya Tekstil 15.137,41 Alacak. 'Evet, sütunların dediği gibi': Alacak = bize ödenecek."""
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx", "d")
    assert {m["label"]: m["means"] for m in soru["question"]["mapping"]} == {"borç": "expense", "alacak": "income"}
    assert soru["question"]["document_kind"] == "open_items"
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    items = {(i.counterparty, i.direction, i.amount_cents) for i in await kalemler(client, org_id)}
    assert ("Yıldız Gıda Ltd", "payable", 1_200_000) in items
    assert ("Kaya Tekstil AŞ", "receivable", 1_513_741) in items


async def test_items_from_an_answered_question_are_in_the_radar_the_customer_list_and_the_briefing(env, monkeypatch):
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx", "r")
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    ids = sorted(i["id"] for i in (await client.get("/api/v1/ledger/open-items", headers=headers)).json()["data"])
    assert ids == (await sayilar(client, org_id))["ids"]
    assert len(ids) == 6
    radar = (await client.get("/api/v1/ledger/cash-radar", params={"anchor_date": "2026-11-20"}, headers=headers)).json()["data"]
    assert radar["overdue_receivables"], "vadesi geçmiş alacaklar radara girmedi"
    sirket = (await client.get("/api/v1/ledger/customers", headers=headers)).json()["data"]["customers"]
    assert sirket, "müşteri listesi boş"
    brief = (await client.get("/api/v1/briefing/monday", params={"anchor_date": "2026-11-20"}, headers=headers)).json()["data"]
    assert brief["state"] != "no_data"
    assert "Açık fatura yok" not in brief["full_text"]


async def test_a_second_identical_answer_changes_nothing(env, monkeypatch):
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx", "i")
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    before = await sayilar(client, org_id)
    decisions = await say(client, Decision, kind="file_direction_answer")
    again = await yanitla(client, headers, job_id, soru, "as_read")
    assert again.status_code == 200
    assert again.json()["data"]["already_answered"] is True
    assert again.json()["data"]["resolved"] == 0
    assert await sayilar(client, org_id) == before
    assert await say(client, Decision, kind="file_direction_answer") == decisions


async def test_changing_the_answer_later_flips_the_direction_and_adds_nothing(env, monkeypatch):
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx", "f")
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    before = await sayilar(client, org_id)
    transactions = await say(client, Transaction, job_id=job_id)
    res = await yanitla(client, headers, job_id, soru, "inverted")
    assert res.status_code == 200, res.text
    assert res.json()["data"]["changed"] is True
    assert res.json()["data"]["flipped"] == 6
    after = await sayilar(client, org_id)
    assert after["ids"] == before["ids"]                                     # aynı kalemler, kimlikleri korunur
    assert (after["alacak"], after["borc"]) == (before["borc"], before["alacak"])
    assert (after["kalem"], after["defter"]) == (before["kalem"], before["defter"])
    assert await say(client, Transaction, job_id=job_id) == transactions
    items = {(i.counterparty, i.direction, i.amount_cents) for i in await kalemler(client, org_id)}
    assert ("Kaya Tekstil AŞ", "payable", 1_513_741) in items
    assert ("Yıldız Gıda Ltd", "receivable", 1_200_000) in items
    # ... ve geri: ilk cevaba dönmek yine aynı kalemleri çevirir
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    assert await sayilar(client, org_id) == before
    assert await say(client, Decision, kind="file_direction_answer") == 3


async def test_the_answer_cannot_be_changed_once_a_payment_is_matched_to_an_item(env, monkeypatch):
    client, _ = env
    headers, org_id, job_id, soru = await hazir(env, monkeypatch, "v02_ayri_borc_alacak_etiketsiz_toplam.xlsx", "p")
    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    async with client._maker() as db:
        item = (await kalemler_db(db, org_id))[0]
        item.paid_cents = 1000
        await db.commit()
    before = await sayilar(client, org_id)
    res = await yanitla(client, headers, job_id, soru, "inverted")
    assert res.status_code == 422
    assert "eşleşmiş bir ödeme" in res.text, res.text
    assert await sayilar(client, org_id) == before


async def test_while_the_question_is_open_the_radar_and_the_briefing_say_held_not_none(env, monkeypatch):
    """Cevaplanmamış yön sorusu: radar ve bülten "yok" demez; yüklenen fatura sayısını ve nedenini söyler."""
    client, _ = env
    headers, _org_id, job_id, soru = await hazir(env, monkeypatch, "rapor_duzeni_1_cari_unvan_tur_alacak_borc.xlsx", "h")
    assert soru is not None
    radar = (await client.get("/api/v1/ledger/cash-radar", params={"anchor_date": "2026-11-20"}, headers=headers)).json()["data"]
    expected = "16 fatura yüklendi; yönü belirtilmediği için hesaba katılmadı."
    assert radar["held_open_invoices"] == {"count": 16, "files": 1, "text": expected, "path": "/bekleyen-kayitlar"}
    assert radar["inflow_scope"]["no_receivables"].startswith(expected)
    brief = (await client.get("/api/v1/briefing/monday", params={"anchor_date": "2026-11-20"}, headers=headers)).json()["data"]
    assert brief["full_text"].count(expected) == 1

    assert "henüz veri yok" not in brief["full_text"]

    assert (await yanitla(client, headers, job_id, soru, "as_read")).status_code == 200
    after = (await client.get("/api/v1/ledger/cash-radar", params={"anchor_date": "2026-11-20"}, headers=headers)).json()["data"]
    assert after["held_open_invoices"] is None
