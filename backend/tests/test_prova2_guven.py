# ruff: noqa: F811
"""Pilot rehearsal 2 (2026-12-17): three things that broke the owner's trust on the first day.

1. The decision packet showed euro amounts under the lira sign, "12-month" figures from five rows, a raw category key
   ("other_expense"), and a card for a file that added nothing.
2. "An analysis step could not finish" appeared on a clean run: the verifier's HOLD was recorded as a failed step.
3. The company P&L added the bank receipts AND the still-open invoices of the same customers: 1.753.350,50 revenue, a
   net profit of 331.299,75 while the cash flow said -237.700,50.

The rows are the rehearsal's own files (tests/fixtures/prova2), read by the real ingest, worker and ledger.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio

from app.core import clock as _clock
from app.models.agent_job import AgentJob
from app.models.analysis_job import AnalysisJob
from app.platform.run_gate import evaluate
from tests.api_helpers import arka_plan_bitsin, kullanici
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401  (shared client fixture)

pytestmark = pytest.mark.real_currency
DOSYALAR = Path(__file__).resolve().parent / "fixtures" / "prova2"
BUGUN = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
ISTEK = "/api/v1/held-rows/file-direction"


@pytest_asyncio.fixture
async def env(ortam, monkeypatch, tmp_path):
    from app.config import get_settings

    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(tmp_path / "depo"), raising=False)
    _clock.pin(BUGUN)
    client, _ = ortam
    headers, org_id, user_id = await kullanici(client, "prova2@example.com")
    from app.services.usage_meter import grant_pilot_plan

    async with client._maker() as db:
        await grant_pilot_plan(db, org_id)
        await db.commit()
    yield client, headers, org_id, user_id


async def yukle(env, ad: str, *, yon: str | None = "sign_correct", icerik: bytes | None = None) -> str:
    """One upload as the owner does it: the file, then the one direction question if it is asked."""
    from app.services.ingest import ekle
    from app.services.ingest.recognize import tani
    from app.services.review_continuation import devam_et
    from app.worker import run_cfo_analysis

    client, headers, org_id, user_id = env
    veri = icerik if icerik is not None else (DOSYALAR / ad).read_bytes()
    async with client._maker() as db:
        sonuc = await ekle._finansal_ekle(veri, ad, tani(veri, ad), ekle.Sahip(org_id, user_id), db)
    assert sonuc["durum"] == ekle.EKLENDI, sonuc
    job_id = str(sonuc["job_id"])
    assert (await run_cfo_analysis({}, job_id)).get("ok") is True
    for soru in (await client.get("/api/v1/held-rows/file-questions", headers=headers)).json()["data"]["files"]:
        if soru["job_id"] == job_id:
            r = await client.post(ISTEK, headers=headers, json={"job_id": job_id, "file_key": soru["file_key"], "answer": yon})
            assert r.status_code == 200, r.text
    async with client._maker() as db:
        if str((await db.get(AnalysisJob, job_id)).status) == "completed":
            await devam_et(job_id)
    await arka_plan_bitsin()
    return job_id


async def kuyruk(client, headers) -> list[dict[str, Any]]:
    return (await client.get("/api/v1/agent-jobs/review-queue", headers=headers)).json()["data"]


# ── 2. a hold is not a failure ───────────────────────────────────────────────────────────────────────────────────

def test_the_verifiers_hold_is_not_a_failed_step_but_a_broken_step_still_is():
    held = {"logs": [{"step": "pnl", "ok": True, "confidence": 0.9},
                     {"step": "verifier", "ok": False, "detail": "skill flagged needs_review", "confidence": 0.85}],
            "awaiting_review": True}
    gate = evaluate(held)
    assert [s.status for s in gate.steps] == ["ok", "held"]           # the old runs (no status field) read the same
    assert not any("Başarısız" in r for r in gate.reasons)
    new = evaluate({**held, "logs": [held["logs"][0], {"step": "verifier", "ok": False, "status": "held"}]})
    assert [s.status for s in new.steps] == ["ok", "held"]
    broken = evaluate({"logs": [{"step": "cashflow", "ok": False, "detail": "Cash flow error: x"}], "min_confidence": 0.9})
    assert broken.awaiting_review and "Başarısız adım: cashflow." in broken.reasons


def test_a_step_skipped_on_purpose_is_skipped_not_failed():
    gate = evaluate({"logs": [{"step": "narrative", "status": "skipped", "message": "AI kapalı"},
                              {"step": "pnl", "ok": True, "confidence": 0.95}], "min_confidence": 0.95})
    assert [s.status for s in gate.steps] == ["skipped", "ok"] and not gate.awaiting_review


async def test_a_clean_run_held_only_by_the_currency_question_shows_no_failure_notice(env):
    client, headers, _, _ = env
    await yukle(env, "banka-tl-ekstre.csv")
    await yukle(env, "acik-alacaklar.csv")                      # an open invoice list: the currency now has to be chosen
    queue = await kuyruk(client, headers)
    assert [(q["agent_type"], q["technical"], q["failed_steps"]) for q in queue] == [("cfo", False, [])]
    (reason,) = queue[0]["gate"]["reasons"]
    assert "para birimi" in reason and "Başarısız" not in reason


async def test_a_real_failure_is_listed_by_step_so_the_notice_can_name_it(env):
    client, headers, org_id, _ = env
    from app.models.agent_job import AgentJobStatus

    gate = {"awaiting_review": True, "min_confidence": 0.9, "reasons": ["Başarısız adım: cashflow."],
            "steps": [{"step": "pnl", "ok": True, "status": "ok"}, {"step": "cashflow", "ok": False, "status": "failed"}]}
    async with client._maker() as db:
        db.add(AgentJob(agent_type="cfo", org_id=org_id, status=AgentJobStatus.AWAITING_REVIEW, progress=100,
                        result_json={"gate": gate}))
        await db.commit()
    (item,) = await kuyruk(client, headers)
    assert item["technical"] is True and item["failed_steps"] == ["cashflow"]


# ── 1. the decision packet ───────────────────────────────────────────────────────────────────────────────────────

def test_presets_say_which_category_in_turkish_and_are_withheld_without_twelve_months():
    from app.services.counterfactual_engine import compute_presets
    from app.services.decision_packet import build_preset_options

    pnl = {"currency": "EUR", "opex": {"other_expense": 125_050}, "total_opex": 125_050, "revenue": 700_000}
    assert [o.label for o in compute_presets(pnl, {}, {})][1] == "Diğer gider %20 kesinti"
    month = {"net_change": 1, "monthly_series": [{"month": "2026-12", "net": 1}]}
    options = build_preset_options(pnl, month, {})
    assert [o["available"] for o in options] == [True, False, False, False]   # the baseline only
    assert "1 ayı kapsıyor" in options[2]["unavailable_reason"]
    year = {"net_change": 1, "monthly_series": [{"month": f"2026-{m:02d}", "net": 1} for m in range(1, 13)]}
    assert "yalnız TL ile çalışır" in build_preset_options(pnl, year, {})[2]["unavailable_reason"]   # engine text is lira


async def test_the_packet_of_a_mixed_currency_file_says_its_currency_and_period_and_makes_no_twelve_month_claim(env):
    client, headers, _, _ = env
    await yukle(env, "karisik-ekstre.csv")
    kopya = (DOSYALAR / "karisik-ekstre-kopya.csv").read_bytes().replace(
        b"11.12.2026;Gelen havale - DENEME ALICI GMBH;2.000,00;EUR",
        b"11.12.2026;Gelen havale - DENEME ALICI GMBH;2.000,00;EUR\n15.12.2026;Banka masrafi;-30,00;EUR",
    )
    job_id = await yukle(env, "karisik-ekstre-yeni.csv", icerik=kopya)
    packet = (await client.get(f"/api/v1/analysis/{job_id}/decision-packet", headers=headers)).json()
    sit = (packet.get("data") or packet)["situation"]
    # Before: revenue_12m 700000 shown as "₺7.000" and "other_expense ₺1.251" (the euro amounts, labelled lira).
    assert sit["currency"] == "EUR" and "TRY" not in str(sit["currency"])
    assert sit["revenue_12m"] is None and sit["revenue_period"] == 700_000
    assert (sit["period_months"], sit["period_from"], sit["period_to"]) == (1, "2026-12", "2026-12")
    assert "₺7.500,00" in sit["currency_note"]                       # the lira rows are named beside, never added
    options = (packet.get("data") or packet)["options"]
    assert [o["available"] for o in options] == [True, False, False, False]


async def test_a_second_upload_of_the_same_file_creates_no_approval_card(env):
    client, headers, _, _ = env
    await yukle(env, "karisik-ekstre.csv")
    kopya_id = await yukle(env, "karisik-ekstre-kopya.csv")
    async with client._maker() as db:
        job = await db.get(AnalysisJob, kopya_id)
        assert str(job.status) == "completed" and job.result_metadata["ledger"]["new"] == 0
    assert (await client.get("/api/v1/analyses/held", headers=headers)).json()["data"] == []


# ── a duplicate completes without a card only when nothing is owed: never over a real failure, never over a first
#    upload that is itself still waiting ──────────────────────────────────────────────────────────────────────────

async def _bank(env, ad: str, *, dublikat: bool = False, **kw) -> str:
    """The TL statement of the rehearsal; `dublikat`: the same rows in a file with other bytes (a new upload)."""
    veri = (DOSYALAR / "banka-tl-ekstre.csv").read_bytes() + (b"\n\n" if dublikat else b"")
    return await yukle(env, ad, icerik=veri, **kw)


async def _durum(env, job_id: str) -> tuple[str, bool, int]:
    async with env[0]._maker() as db:
        job = await db.get(AnalysisJob, job_id)
        return str(job.status), bool(job.awaiting_review), (job.result_metadata or {}).get("ledger", {}).get("new")


async def test_a_duplicate_upload_keeps_its_card_when_a_step_really_failed(env, monkeypatch):
    import app.agents.orchestrator as orch
    from app.agents.state import SkillResult

    await _bank(env, "banka-tl-ekstre.csv")

    async def vergi_bozuk(state, config):
        return SkillResult(ok=False, detail="Tax error: boom", needs_review=True)

    monkeypatch.setattr(orch, "run_tax", vergi_bozuk)
    kopya = await _bank(env, "banka-tl-kopya.csv", dublikat=True)
    assert await _durum(env, kopya) == ("awaiting_review", True, None)    # the rows are already there, and the failure is still shown


async def test_the_same_duplicate_held_only_by_a_review_request_completes_without_a_card(env, monkeypatch):
    import app.agents.orchestrator as orch
    from app.agents.state import SkillResult

    async def vergi_ister(state, config):
        return SkillResult(ok=True, detail="Tax calendar built", needs_review=True)

    await _bank(env, "banka-tl-ekstre.csv")
    monkeypatch.setattr(orch, "run_tax", vergi_ister)
    kopya = await _bank(env, "banka-tl-kopya.csv", dublikat=True)
    assert await _durum(env, kopya) == ("completed", False, 0)


async def test_a_first_upload_that_is_held_stays_held(env, monkeypatch):
    import app.agents.orchestrator as orch
    from app.agents.state import SkillResult

    async def vergi_ister(state, config):
        return SkillResult(ok=True, detail="Tax calendar built", needs_review=True)

    monkeypatch.setattr(orch, "run_tax", vergi_ister)
    first = await _bank(env, "banka-tl-ekstre.csv")
    status, held, new = await _durum(env, first)
    assert (status, held) == ("awaiting_review", True) and new is None   # held: its rows wait for the approval, nothing is dropped as "nothing to approve"


async def test_a_duplicate_of_a_first_upload_that_still_awaits_approval_does_not_complete(env, monkeypatch):
    import app.agents.orchestrator as orch
    from app.agents.state import SkillResult

    async def vergi_ister(state, config):
        return SkillResult(ok=True, detail="Tax calendar built", needs_review=True)

    monkeypatch.setattr(orch, "run_tax", vergi_ister)
    first = await _bank(env, "banka-tl-ekstre.csv")
    assert (await _durum(env, first))[:2] == ("awaiting_review", True)
    kopya = await _bank(env, "banka-tl-kopya.csv", dublikat=True)
    assert await _durum(env, kopya) == ("awaiting_review", True, None)

def test_the_chat_context_writes_a_computed_zero_as_zero_and_a_missing_figure_as_missing():
    from app.agents.chat_agent import _build_executive_context

    base = {"currency": "TRY", "base_state": "confirmed", "net_margin": 0.0}
    zero = _build_executive_context(ceo_result={"financial_summary": {**base, "revenue_cents": 0, "net_income_cents": 0,
                                                                       "figures_not_computed": []}})
    assert "Revenue: ₺0" in zero
    gone = _build_executive_context(ceo_result={"financial_summary": {**base, "revenue_cents": 0, "net_income_cents": 0,
                                                                       "figures_not_computed": ["revenue", "net_income", "net_margin"]}})
    assert "Revenue: hesaplanmadı" in gone and "Net Income: hesaplanmadı (hesaplanmadı margin)" in gone
