"""The two upload doors read an open receivable list the same way.

`/veri/ekle` ("Verilerimi bağla") recognises the file and rewrites it as the analysis reads statements.
`/data-quality/validate-and-upload` (the old bulk upload, still the accountant's door with `?client=`) stored the file as it
came: every row became a "line cannot be read" hold with the whole CSV line as its description, and a USD row lost its currency.
"""
from __future__ import annotations

import pytest_asyncio

import app.database as database
from tests.api_helpers import arka_plan_bitsin, bellek_istemcisi, kullanici

# "Cari Unvan", not "Müşteri": a "Müşteri" header proves the rows are receivables (pilot rehearsal 5), so that file asks nothing and
# holds no row, and this test reads the doors through the rows a person is asked about.
ALACAK = (
    "Cari Unvan;Fatura No;Fatura Tarihi;Vade Tarihi;Kalan Tutar;Para Birimi\n"
    "ÖRNEK MARKET ZİNCİRİ A.Ş.;FT-2026-0412;20.10.2026;25.11.2026;215.000,00;TRY\n"
    "ÖRNEK MARKET ZİNCİRİ A.Ş.;FT-2026-0455;20.11.2026;20.12.2026;190.000,00;TRY\n"
    "KÜÇÜK BÜFE;FT-2026-0460;22.11.2026;22.12.2026;24.500,00;TRY\n"
    "RESTORAN LEZZET LTD.;FT-2026-0431;05.11.2026;05.12.2026;62.400,00;TRY\n"
    "ANONİM KAFE;FT-2026-0470;01.12.2026;;8.750,00;TRY\n"
    "EXPORT BUYER EXAMPLE INC;EX-2026-007;15.12.2026;15.01.2027;4.800,00;USD\n"
).encode("utf-8-sig")


@pytest_asyncio.fixture
async def ortam(monkeypatch):
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(database, "get_session_factory", lambda eng=None: c._maker)
        monkeypatch.setattr(database, "session_factory", lambda: c._maker)
        monkeypatch.setattr(database, "engine", lambda: None)

        async def llm_yok(raw_text, settings):
            return []

        monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", llm_yok)

        # The analysis is run by the test itself: whether a broker happens to answer must not decide the result.
        async def kuyruga_alindi(job_id, budget_input=None):
            return "queued"

        monkeypatch.setattr("app.worker.enqueue_analysis", kuyruga_alindi)
        yield c
        await arka_plan_bitsin()


async def _held(client, headers):
    """The rows waiting for a person once the analysis has run."""
    from app.worker import run_cfo_analysis

    jobs = (await client.get("/api/v1/jobs", headers=headers)).json()["data"]
    assert jobs
    for j in jobs:
        assert (await run_cfo_analysis({}, str(j.get("id") or j["job_id"]))).get("ok") is True
    rows = (await client.get("/api/v1/held-rows", headers=headers)).json()["data"]["rows"]
    return sorted((r["amount_cents"], r["currency"], r["description"]) for r in rows)


async def test_both_doors_hold_the_same_rows_with_the_same_amounts_and_currencies(ortam):
    client = ortam
    h1, *_ = await kullanici(client, "baglan@example.com")
    r = await client.post("/api/v1/veri/ekle", files=[("files", ("acik-alacaklar.csv", ALACAK, "text/csv"))], headers=h1)
    assert r.status_code == 201, r.text
    via_baglan = await _held(client, h1)

    h2, *_ = await kullanici(client, "yukle@example.com")
    r = await client.post("/api/v1/data-quality/validate-and-upload", files={"file": ("acik-alacaklar.csv", ALACAK, "text/csv")}, headers=h2)
    assert r.status_code == 200 and r.json()["data"]["job_id"], r.text
    via_upload = await _held(client, h2)

    assert (480000, "USD", "EXPORT BUYER EXAMPLE INC EX-2026-007") in via_baglan
    assert (21500000, "TRY", "ÖRNEK MARKET ZİNCİRİ A.Ş. FT-2026-0412") in via_baglan
    assert len(via_baglan) == 6
    assert via_upload == via_baglan  # not ";"-joined CSV lines, and the USD row keeps USD


async def test_the_accountant_door_keeps_the_client_on_the_job(ortam):
    from app.models.analysis_job import AnalysisJob
    from app.models.smmm_portal import SMMMMuhasebeci, SMMMMusteriKayit

    client = ortam
    h, _org, user_id = await kullanici(client, "musavir@example.com")
    async with client._maker() as db:
        m = SMMMMuhasebeci(user_id=user_id, unvan="SMMM Ahmet", oda_no="34-1")
        db.add(m)
        await db.flush()
        c = SMMMMusteriKayit(muhasebeci_id=m.id, firma_adi="Örnek Müşteri Ltd.")
        db.add(c)
        await db.commit()
        client_id = c.id
    r = await client.post(f"/api/v1/data-quality/validate-and-upload?client_id={client_id}",
                          files={"file": ("acik-alacaklar.csv", ALACAK, "text/csv")}, headers=h)
    assert r.status_code == 200, r.text
    job_id = r.json()["data"]["job_id"]
    assert job_id
    async with client._maker() as db:
        assert (await db.get(AnalysisJob, job_id)).smmm_client_id == client_id
