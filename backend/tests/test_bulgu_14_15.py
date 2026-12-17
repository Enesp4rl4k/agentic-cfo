"""Findings 14 and 15: a company needs a name, changing its currency is a stated decision, and a rejection
carries only the reason the person wrote.
"""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.decision import Decision
from app.models.organization import Organization
from app.models.transaction import Transaction
from app.services.execution import action_runner
from app.services.ledger import append_job
from app.services.negotiation.boardroom import BoardroomConsensus, BoardroomDebateResult
from app.services.negotiation.boardroom_memory import BoardroomMemoryService
from app.services.org_provisioning import InvalidOrgName, clean_org_name
from tests.api_helpers import bellek_istemcisi, kullanici


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


# -- 14a: names -------------------------------------------------------------------------------

def test_clean_org_name_trims_and_refuses_blank() -> None:
    assert clean_org_name("  Kaya Mensucat  ") == "Kaya Mensucat"
    for blank in ("", "   ", "\t\n", None):
        with pytest.raises(InvalidOrgName):
            clean_org_name(blank)


@pytest.mark.asyncio
async def test_rename_to_spaces_is_refused_in_turkish_and_name_is_kept(client) -> None:
    headers, org_id, _ = await kullanici(client, "ad-bos@example.com", role="owner")
    res = await client.patch("/api/v1/org/me", headers=headers, json={"name": "     "})
    assert res.status_code == 422
    assert "boş bırakılamaz" in res.json()["error"]
    async with client._maker() as db:
        assert (await db.get(Organization, org_id)).name == "ad-bos@example.com"
    ok = await client.patch("/api/v1/org/me", headers=headers, json={"name": "  Yeni Ad  "})
    assert ok.status_code == 200
    async with client._maker() as db:
        assert (await db.get(Organization, org_id)).name == "Yeni Ad"


@pytest.mark.asyncio
async def test_creating_a_company_with_a_blank_name_is_refused(client) -> None:
    headers, _, _ = await kullanici(client, "ad-yeni@example.com", attach_org=False, role="owner")
    res = await client.post("/api/v1/org/create", headers=headers, json={"name": "    "})
    if res.status_code == 403:  # registration closed outside REGISTRATION_MODE=open: the refusal comes first
        pytest.skip("company creation is closed in this mode")
    assert res.status_code == 422 and "boş bırakılamaz" in res.json()["error"]


@pytest.mark.asyncio
async def test_a_company_already_saved_with_a_blank_name_still_loads(client) -> None:
    headers, org_id, _ = await kullanici(client, "ad-eski@example.com", role="owner")
    async with client._maker() as db:
        (await db.get(Organization, org_id)).name = "   "
        await db.commit()
    res = await client.get("/api/v1/org/me", headers=headers)
    assert res.status_code == 200 and res.json()["data"]["name"] == "   "


# -- 14b: the company currency ----------------------------------------------------------------

async def _ledger(client, org_id: str, user_id: str, rows: list[tuple[str, int]]) -> None:
    async with client._maker() as db:
        job = AnalysisJob(filename="a.csv", file_path="/a.csv", file_type="csv", org_id=org_id,
                          user_id=user_id, status=JobStatus.COMPLETED)
        db.add(job)
        await db.flush()
        for i, (cur, kurus) in enumerate(rows):
            db.add(Transaction(job_id=job.id, amount_kurus=kurus, currency=cur, type="income", category="revenue",
                               description=f"islem {i}", transaction_date=datetime(2026, 3, 3 + i, tzinfo=UTC)))
        await db.commit()
        await append_job(db, job.id)


async def _confirmed(client, headers, code: str):
    res = await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": code})
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_changing_the_currency_of_a_company_with_data_needs_an_explicit_yes(client) -> None:
    headers, org_id, uid = await kullanici(client, "para-veri@example.com", role="owner")
    await _ledger(client, org_id, uid, [("TRY", 500_000), ("TRY", 400_000)])
    await _confirmed(client, headers, "TRY")

    ask = await client.get("/api/v1/org/base-currency?to=USD", headers=headers)
    change = ask.json()["data"]["change"]
    assert change == {"from": "TRY", "to": "USD", "rows_left_out": 2, "needs_confirmation": True, "from_confirmed": True}

    refused = await client.post("/api/v1/org/base-currency", headers=headers, json={"currency": "USD"})
    assert refused.status_code == 409
    body = refused.json()
    assert body["details"]["error_code"] == "base_currency_change_needs_confirmation"
    assert body["details"]["rows_left_out"] == 2 and "çevrilmez" in body["error"]
    async with client._maker() as db:
        assert (await db.get(Organization, org_id)).base_currency == "TRY"   # nothing changed

    done = await client.post("/api/v1/org/base-currency", headers=headers,
                             json={"currency": "USD", "acknowledge_change": True})
    assert done.status_code == 200
    async with client._maker() as db:
        assert (await db.get(Organization, org_id)).base_currency == "USD"
        rows = (await db.execute(select(Transaction))).scalars().all()
        assert {r.currency for r in rows} == {"TRY"} and sorted(r.amount_kurus for r in rows) == [400_000, 500_000]
        decision = (await db.execute(select(Decision).where(Decision.kind == "base_currency_confirmation"))).scalars().all()[-1]
        assert decision.after["acknowledged_rows_left_out"] == 2


@pytest.mark.asyncio
async def test_no_data_means_no_friction_and_same_value_is_not_a_change(client) -> None:
    headers, _, _ = await kullanici(client, "para-bos@example.com", role="owner")
    await _confirmed(client, headers, "TRY")
    assert (await client.get("/api/v1/org/base-currency?to=USD", headers=headers)).json()["data"]["change"][
        "needs_confirmation"] is False
    await _confirmed(client, headers, "USD")
    headers2, org2, uid2 = await kullanici(client, "para-ayni@example.com", role="owner")
    await _ledger(client, org2, uid2, [("TRY", 100_000)])
    await _confirmed(client, headers2, "TRY")
    await _confirmed(client, headers2, "TRY")      # the same currency again: not a change


@pytest.mark.asyncio
async def test_first_choice_among_mixed_currencies_is_not_a_change(client) -> None:
    headers, org_id, uid = await kullanici(client, "para-karma@example.com", role="owner")
    await _ledger(client, org_id, uid, [("TRY", 100_000), ("USD", 200_000), ("TRY", 300_000)])
    await _confirmed(client, headers, "USD")        # nobody had chosen: there was no headline to change


# -- 15: rejection without a reason -----------------------------------------------------------

def _debate(items: list[str]) -> BoardroomDebateResult:
    return BoardroomDebateResult(
        topic="t", round_1_statements=[], round_2_statements=[],
        consensus=BoardroomConsensus(topic="t", resolution_status="Uzlaşıldı", final_decision="x",
                                     confidence_score=0.9, action_items=items),
    )


@pytest.fixture
def memory(tmp_path: Path, monkeypatch) -> BoardroomMemoryService:
    svc = BoardroomMemoryService(storage_path=tmp_path / "d.json")
    monkeypatch.setattr(action_runner, "get_boardroom_memory", lambda: svc)
    monkeypatch.setattr("app.api.actions.get_boardroom_memory", lambda: svc)
    monkeypatch.setattr(action_runner, "_global_action_runner", None)
    return svc


async def _rejected(client, memory, payload: dict, email: str):
    headers, org_id, _ = await kullanici(client, email, role="owner")
    record = memory.save_debate("t", "", ["x"], _debate(["CFO: Vergi ödemesi için EFT taslağı hazırla."]), org_id=org_id)
    action_id = record.action_items[0].id
    res = await client.post(f"/api/v1/actions/{action_id}/reject", headers=headers, json=payload)
    async with client._maker() as db:
        decision = (await db.execute(select(Decision).where(Decision.target_id == action_id))).scalars().one()
    return res, memory.get_action_by_id(action_id), decision


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [{}, {"reason": None}, {"reason": ""}, {"reason": "   "}])
async def test_a_rejection_without_a_reason_stores_no_reason(client, memory, payload) -> None:
    res, action, decision = await _rejected(client, memory, payload, f"ret{len(str(payload))}@example.com")
    assert res.status_code == 200 and res.json()["reason"] is None
    assert action.status == "rejected" and action.execution_result["reason"] is None
    assert decision.reason is None


@pytest.mark.asyncio
async def test_a_rejection_keeps_the_persons_own_words_trimmed(client, memory) -> None:
    res, action, decision = await _rejected(client, memory, {"reason": "  Bütçe yok  "}, "ret-yazili@example.com")
    assert res.json()["reason"] == "Bütçe yok"
    assert action.execution_result["reason"] == "Bütçe yok" and decision.reason == "Bütçe yok"


@pytest.mark.asyncio
async def test_the_actor_is_never_a_guessed_role(client, memory) -> None:
    _, action, _ = await _rejected(client, memory, {}, "kimlik@example.com")
    assert action.execution_result["rejected_by"] == "kimlik@example.com"


def test_the_actor_falls_back_to_a_name_then_an_id_never_a_role() -> None:
    from types import SimpleNamespace

    from app.api.actions import _actor_of

    assert _actor_of(SimpleNamespace(email="", full_name=" Ayşe Y ", id="u1")) == "Ayşe Y"
    assert _actor_of(SimpleNamespace(email=None, full_name=None, id="u1")) == "u1"
    assert _actor_of(SimpleNamespace(email="a@b.c", full_name="X", id="u1")) == "a@b.c"


def test_no_canned_reason_is_written_on_a_persons_behalf() -> None:
    root = Path(__file__).resolve().parents[2]
    for rel in ("backend/app/api/actions.py", "backend/app/services/execution/action_runner.py",
                "frontend/src/lib/api/actions.ts", "backend/app/api/analysis.py", "backend/app/api/agent_jobs.py"):
        text = (root / rel).read_text(encoding="utf-8")
        assert "uygun bulunmadı" not in text and "tarafından reddedildi" not in text, rel
        assert 'getattr(user, "email", "CEO")' not in text, rel
