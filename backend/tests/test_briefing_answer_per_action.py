"""Bir yanıt, gösterilen EYLEME aittir; haftaya değil.

Sahip "Yaptım" dedi (Gama'ya tahsilat takibi); gün içinde yeni ekstre geldi, haftanın eylemi Alfa oldu ve ekran Alfa'nın
altında "Yanıtınız kayıtlı: Yaptım" yazdı: sahibin hiç görmediği bir eyleme verilmiş gibi. Şimdi: yeni eylem yanıtsız gelir,
önceki yanıt tek satır geçmiş olarak (`previous_answer`) görünür, `/kararlar` kayıtları olduğu gibi kalır, eylem geri
dönerse kendi yanıtı yeniden görünür.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest_asyncio
from sqlalchemy import select

from app.core import clock
from app.models.decision import Decision
from app.models.decision_log import DecisionLog
from app.models.open_item import OpenItem
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement, upload
from tests.test_receivable_chase import _item

P = "/api/v1"
NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
ANCHOR = "2025-02-01"


@pytest_asyncio.fixture
async def client():
    with clock.pinned(NOW):
        async with bellek_istemcisi() as c:
            yield c


async def _company(client, tag: str):
    headers, org_id, _ = await kullanici(client, f"{tag}@eylem.com")
    await upload(client, org_id, {"amount_cents": 80_000_00, "transaction_date": "2025-01-31", "type": "income"},
                 meta=statement("2025-01-31", 80_000_00))
    return headers, org_id


async def _receivable(client, org_id: str, name: str, cents: int, n: int) -> str:
    return await _item(client, org_id, n=n, counterparty=name, amount_cents=cents,
                       issue_date=date(2025, 1, 10), due_date=date(2025, 2, 3))


async def _get(client, headers) -> dict:
    return (await client.get(f"{P}/briefing/monday?anchor_date={ANCHOR}", headers=headers)).json()["data"]


async def _respond(client, headers, briefing: dict, response: str):
    return await client.post(f"{P}/briefing/monday/respond", headers=headers, json={
        "response": response, "anchor_date": ANCHOR, "fingerprint": briefing["fingerprint"]})


async def _logs(client, org_id: str) -> list[DecisionLog]:
    async with client._maker() as db:
        return list((await db.execute(select(DecisionLog).where(DecisionLog.org_id == org_id).order_by(DecisionLog.created_at))).scalars())


async def _statements(client, org_id: str) -> list[Decision]:
    async with client._maker() as db:
        return list((await db.execute(select(Decision).where(
            Decision.org_id == org_id, Decision.target_type == "briefing").order_by(Decision.decided_at))).scalars())


async def _settle(client, item_id: str, status: str) -> None:
    async with client._maker() as db:
        (await db.get(OpenItem, item_id)).status = status
        await db.commit()


async def test_an_answer_belongs_to_its_action_and_comes_back_with_it(client):
    headers, org_id = await _company(client, "a-b-a")
    gama = await _receivable(client, org_id, "Gama Market", 50_000_00, 1)

    a = await _get(client, headers)
    assert "Gama Market" in a["action_title"]
    assert a["answer"] is None
    assert a["previous_answer"] is None
    first = await _respond(client, headers, a, "done")
    assert first.status_code == 200
    answered = await _get(client, headers)
    assert answered["answer"]["response"] == "done"
    assert answered["previous_answer"] is None

    # a new statement moves the week's action to Alfa: the screen must not call Gama's answer Alfa's
    alfa = await _receivable(client, org_id, "Alfa Ltd.", 184_500_00, 2)
    b = await _get(client, headers)
    assert "Alfa Ltd." in b["action_title"]
    assert b["fingerprint"] != a["fingerprint"]
    assert b["answer"] is None
    assert b["previous_answer"]["response"] == "done"
    assert "Gama Market" in b["previous_answer"]["action_title"]
    assert b["previous_answer"]["answered_at"]
    assert b["previous_answer"]["decision_id"] == first.json()["data"]["decision_id"]

    # answering Alfa is a second, distinct decision; Gama's record is untouched
    second = await _respond(client, headers, b, "deferred")
    assert second.status_code == 200
    assert second.json()["data"]["decision_id"] != first.json()["data"]["decision_id"]
    logs = await _logs(client, org_id)
    assert [(log.chosen_option_id, "Gama" in log.topic) for log in logs] == [("briefing_done", True), ("briefing_deferred", False)]
    statements = await _statements(client, org_id)
    assert [(s.outcome, s.supersedes_id) for s in statements] == [("reported_done", None), ("deferred", None)]   # two chains, none replaced
    assert len({s.target_id for s in statements}) == 2
    now_b = await _get(client, headers)
    assert now_b["answer"]["response"] == "deferred"
    assert now_b["previous_answer"]["response"] == "done"

    # the action returns to Gama (Alfa is settled): Gama's own answer is shown again, as its own
    await _settle(client, alfa, "settled")
    back = await _get(client, headers)
    assert "Gama Market" in back["action_title"]
    assert back["answer"]["response"] == "done"
    assert back["answer"]["decision_id"] == first.json()["data"]["decision_id"]
    assert back["previous_answer"]["response"] == "deferred"
    assert "Alfa" in back["previous_answer"]["action_title"]
    # the same answer on the returning action is still one record
    again = await _respond(client, headers, back, "done")
    assert again.json()["data"]["decision_id"] == first.json()["data"]["decision_id"]
    assert len(await _logs(client, org_id)) == 2
    assert gama


async def test_the_action_being_the_same_with_another_amount_is_another_action(client):
    """Aynı müşteri ama tutar değiştiyse (kısmi tahsilat, yeni belge) sahibin yanıtladığı iş o değildir."""
    headers, org_id = await _company(client, "tutar")
    item = await _receivable(client, org_id, "Gama Market", 50_000_00, 1)
    a = await _get(client, headers)
    await _respond(client, headers, a, "done")
    async with client._maker() as db:
        (await db.get(OpenItem, item)).amount_cents = 60_000_00
        await db.commit()
    b = await _get(client, headers)
    assert b["answer"] is None
    assert b["previous_answer"]["response"] == "done"


async def test_no_history_line_when_nothing_was_answered_and_none_for_another_organisation(client):
    headers, org_id = await _company(client, "bos")
    await _receivable(client, org_id, "Gama Market", 50_000_00, 1)
    other, other_org = await _company(client, "baska")
    await _receivable(client, other_org, "Gama Market", 50_000_00, 1)
    await _respond(client, other, await _get(client, other), "done")
    assert (await _get(client, headers))["previous_answer"] is None


async def test_an_older_record_without_a_stored_key_still_belongs_to_its_own_action(client):
    """#269'dan önceki kayıtta `action_key` yok: eylem, dondurduğu şeylerden (tür, kalem kimlikleri, tutar) bulunur."""
    headers, org_id = await _company(client, "eski")
    await _receivable(client, org_id, "Gama Market", 50_000_00, 1)
    a = await _get(client, headers)
    await _respond(client, headers, a, "done")
    async with client._maker() as db:
        log = (await db.execute(select(DecisionLog).where(DecisionLog.org_id == org_id))).scalars().one()
        log.expected = {k: v for k, v in log.expected.items() if k not in ("action_key", "statement_target")}
        await db.commit()
    again = await _get(client, headers)
    assert again["answer"]["response"] == "done"
    assert again["previous_answer"] is None
    await _receivable(client, org_id, "Alfa Ltd.", 184_500_00, 2)
    assert (await _get(client, headers))["answer"] is None


async def test_the_decision_history_keeps_both_answers_each_with_its_own_action(client):
    """`/kararlar`: iki yanıt iki ayrı kayıt; her biri kendi eyleminin cümlesini ve tutarını taşır, biri ötekini silmez."""
    headers, org_id = await _company(client, "kararlar")
    await _receivable(client, org_id, "Gama Market", 50_000_00, 1)
    await _respond(client, headers, await _get(client, headers), "done")
    await _receivable(client, org_id, "Alfa Ltd.", 184_500_00, 2)
    await _respond(client, headers, await _get(client, headers), "dismissed")
    rows = (await client.get(f"{P}/decision-history", headers=headers, params={"kind": "owner_statement"})).json()["data"]
    seen = sorted((r["outcome"], r["subject"]["title"]) for r in rows)
    assert [o for o, _ in seen] == ["dismissed", "reported_done"]
    titles = dict(seen)
    assert "Alfa" in titles["dismissed"]
    assert "Gama" in titles["reported_done"]
