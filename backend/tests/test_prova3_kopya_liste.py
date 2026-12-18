# ruff: noqa: F811
"""Pilot rehearsal 3: the same receivable / payable list uploaded twice opened a second approval card
("Dosya okuma adımı tamamlanamadı"), though the owner had already answered every question about it.

Cause: a list whose every row waits for a person (the direction of the amounts) was recorded as a FAILED step with an
error, and the duplicate check treated "rows held" as "rows owed" although each of them came back already answered.
"""
from __future__ import annotations

import pytest

from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (shared client fixture)
from tests.test_prova2_guven import (  # noqa: F401  (shared client fixture and upload helper)
    _durum,
    env,
    yukle,
)

pytestmark = pytest.mark.real_currency
LISTE = (
    "Müşteri;Fatura No;Fatura Tarihi;Vade Tarihi;Kalan Tutar;Para Birimi\n"
    "ÖRNEK MARKET ZİNCİRİ A.Ş.;FT-2026-0412;20.10.2026;25.11.2026;215.000,00;TRY\n"
    "KÜÇÜK BÜFE;FT-2026-0460;22.11.2026;22.12.2026;24.500,00;TRY\n"
    "EXPORT BUYER EXAMPLE INC;EX-2026-007;15.12.2026;15.01.2027;4.800,00;USD\n"
).encode("utf-8-sig")


async def test_the_same_open_item_list_twice_creates_no_second_card(env):
    client, headers, _, _ = env
    first = await yukle(env, "acik-alacaklar.csv", icerik=LISTE)
    assert (await _durum(env, first))[:2] == ("completed", False)   # the person answered the direction: nothing waits
    second = await yukle(env, "acik-alacaklar-kopya.csv", icerik=LISTE + b"\n")
    assert await _durum(env, second) == ("completed", False, 0)
    assert (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"] == []


async def test_the_first_upload_of_the_list_is_held_as_a_question_not_a_failed_step(env):
    """Before the owner answers, the file waits: said as a hold (no failed step, no error)."""
    from app.models.analysis_job import AnalysisJob
    from app.services.ingest import ekle
    from app.services.ingest.recognize import tani
    from app.worker import run_cfo_analysis

    client, headers, org_id, user_id = env
    async with client._maker() as db:
        sonuc = await ekle._finansal_ekle(LISTE, "acik-alacaklar.csv", tani(LISTE, "acik-alacaklar.csv"), ekle.Sahip(org_id, user_id), db)
    job_id = str(sonuc["job_id"])
    assert (await run_cfo_analysis({}, job_id)).get("ok") is True
    held = (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"]
    assert [h["id"] for h in held] == [job_id]
    assert not [r for r in held[0]["reasons"] if r["code"] == "step_flagged"]
    async with client._maker() as db:
        logs = (await db.get(AnalysisJob, job_id)).logs
    assert [lg.get("status") for lg in logs if lg["step"] == "data_ingestion"] == ["held"]


async def test_the_same_list_twice_before_any_answer_keeps_one_card_not_two(env):
    """The first upload still waits on its card: the copy asks nothing new, and says nothing false ("answered", "failed")."""
    from app.services.ingest import ekle
    from app.services.ingest.recognize import tani
    from app.worker import run_cfo_analysis

    client, headers, org_id, user_id = env
    ids = []
    for ad, icerik in (("acik-alacaklar.csv", LISTE), ("acik-alacaklar-kopya.csv", LISTE + b"\n")):
        async with client._maker() as db:
            sonuc = await ekle._finansal_ekle(icerik, ad, tani(icerik, ad), ekle.Sahip(org_id, user_id), db)
        ids.append(str(sonuc["job_id"]))
        assert (await run_cfo_analysis({}, ids[-1])).get("ok") is True
    held = (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"]
    assert [h["id"] for h in held] == [ids[0]]


async def test_a_duplicate_list_keeps_its_card_when_the_file_really_failed(env, monkeypatch):
    import app.agents.orchestrator as orch
    from app.agents.state import SkillResult

    await yukle(env, "acik-alacaklar.csv", icerik=LISTE)

    async def okuma_bozuk(state, config):
        return SkillResult(ok=False, detail="Read error: boom", needs_review=True, confidence=0.0)

    monkeypatch.setattr(orch, "run_data_ingestion", okuma_bozuk)
    second = await yukle(env, "acik-alacaklar-kopya.csv", icerik=LISTE + b"\n")
    assert (await _durum(env, second))[:2] == ("awaiting_review", True)
