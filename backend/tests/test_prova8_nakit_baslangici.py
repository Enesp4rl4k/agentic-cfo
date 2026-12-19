"""Prova 8, bulgu 1 ve 1b: nakit başlangıcı HESAP BAŞINA kanıtlı bakiyelerden kurulur.

Bugünden ileri tarihli ya da hesabı belli olmayan küçük bir ekstre başka hesabın bakiyesinin yerine geçmez ve
soru yanıtlanana kadar hiçbir toplamı değiştirmez; aynı dosya için tek soru sorulur; `cash-radar` hiçbir veri
durumunda HTTP 500 vermez. Rakamlar elle yazıldı (lira): ana hesap 610.490,35, küçük dosya 750,00.
Saat testte 2026-11-25'e sabit (`tests/conftest.py`).
"""
from __future__ import annotations

from typing import Any

import pytest_asyncio

from app.services.bank_accounts import proven_balances
from app.services.cash_radar import compute_cash_radar
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement_meta as _stmt
from tests.radar_helpers import upload

IBAN_KUZEY = "iban:TR640006200012345678901234"
IBAN_B = "iban:TR330006100519786457841326"
IBAN_C = "iban:TR560006200000000000123456"
KUZEY = 610_490_35


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _balances(client, org_id: str) -> dict[str, Any]:
    async with client._maker() as db:
        return await proven_balances(db, org_id)


async def _radar(client, org_id: str):
    async with client._maker() as db:
        return await compute_cash_radar(db, org_id)


async def _kuzey(client, org_id: str) -> str:
    return await upload(client, org_id, meta=_stmt("2026-09-01", "2026-11-20", 1_000_00, KUZEY, identity=IBAN_KUZEY),
                        filename="kuzey.csv")


async def _answer(client, headers, answer: str, question: dict[str, Any]):
    return await client.post("/api/v1/held-rows/account-questions/answer", headers=headers, json={
        "answer": answer, "job_ids_a": question["job_ids_a"], "job_ids_b": question["job_ids_b"],
    })


async def test_a_future_dated_statement_without_an_account_never_becomes_the_opening_cash(client):
    _, org_id, _ = await kullanici(client, "p8a@example.com")
    await _kuzey(client, org_id)
    await upload(client, org_id, meta=_stmt("2026-12-28", "2026-12-30", 1_000_00, 750_00), filename="g1-ileri.csv")
    radar = await _radar(client, org_id)
    assert radar.starting_cash_cents == KUZEY and radar.starting_cash_as_of == "2026-11-20"
    assert [a["name"] for a in radar.opening_cash.accounts] == ["kuzey.csv"]
    assert radar.opening_cash.left_out == [] and radar.account_questions == []
    held = [u for u in radar.unproven_statements if u["filename"] == "g1-ileri.csv"]
    assert len(held) == 1 and "ileri tarihli" in held[0]["reason"] and "2026-12-30" in held[0]["reason"]
    assert radar.shortfall is None or radar.shortfall.shortfall_cents < KUZEY


async def test_a_future_dated_statement_alone_gives_no_cash_today(client):
    _, org_id, _ = await kullanici(client, "p8b@example.com")
    await upload(client, org_id, meta=_stmt("2026-12-28", "2026-12-30", 1_000_00, 750_00), filename="g1-ileri.csv")
    radar = await _radar(client, org_id)
    assert radar.starting_cash_cents is None and radar.opening_cash is None
    assert [u["filename"] for u in radar.unproven_statements] == ["g1-ileri.csv"]


async def test_a_statement_with_no_stated_account_waits_for_its_question_and_changes_no_total(client):
    headers, org_id, _ = await kullanici(client, "p8c@example.com")
    await _kuzey(client, org_id)
    await upload(client, org_id, meta=_stmt("2026-11-22", "2026-11-24", 1_000_00, 750_00), filename="adsiz.csv")
    radar = await _radar(client, org_id)
    # Not today's account balance until a person says which account it is.
    assert radar.starting_cash_cents == KUZEY
    assert [a["name"] for a in radar.opening_cash.accounts] == ["kuzey.csv"]
    assert [u["filename"] for u in radar.unproven_statements] == ["adsiz.csv"]
    assert "hesabı belli değil" in radar.unproven_statements[0]["reason"]
    assert len(radar.account_questions) == 1
    # Another account: it adds up, and the question is gone.
    res = await _answer(client, headers, "different", radar.account_questions[0])
    assert res.status_code == 200
    after = await _radar(client, org_id)
    assert after.starting_cash_cents == KUZEY + 750_00 and after.account_questions == []
    assert after.unproven_statements == []


async def test_one_unnamed_file_asks_one_question_however_many_accounts_there_are(client):
    headers, org_id, _ = await kullanici(client, "p8d@example.com")
    await _kuzey(client, org_id)
    await upload(client, org_id, meta=_stmt("2026-09-01", "2026-11-18", 5_000_00, 40_000_00, identity=IBAN_B), filename="b.csv")
    await upload(client, org_id, meta=_stmt("2026-09-01", "2026-11-19", 6_000_00, 30_000_00, identity=IBAN_C), filename="c.csv")
    await upload(client, org_id, meta=_stmt("2026-11-22", "2026-11-24", 1_000_00, 750_00), filename="adsiz.csv")
    found = await _balances(client, org_id)
    assert len(found["questions"]) == 1
    # The three named accounts add up; the unnamed one is not in the sum.
    assert found["opening"]["balance_cents"] == KUZEY + 40_000_00 + 30_000_00
    res = await _answer(client, headers, "different", found["questions"][0])
    assert res.status_code == 200
    after = await _balances(client, org_id)
    assert after["questions"] == []
    assert after["opening"]["balance_cents"] == KUZEY + 40_000_00 + 30_000_00 + 750_00


async def test_cash_radar_answers_200_with_a_statement_whose_currency_could_not_be_read(client):
    headers, org_id, _ = await kullanici(client, "p8e@example.com")
    await _kuzey(client, org_id)
    await upload(client, org_id, meta=_stmt("2026-11-22", "2026-11-24", 1_000_00, 750_00, currency=None), filename="para-birimsiz.csv")
    res = await client.get("/api/v1/ledger/cash-radar", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert len(data["account_questions"]) == 1
    assert data["account_questions"][0]["a"]["currency"] and data["account_questions"][0]["b"]["currency"]


async def test_cash_radar_never_answers_500_when_the_computation_breaks(client, monkeypatch):
    headers, _, _ = await kullanici(client, "p8f@example.com")

    async def boom(*args, **kwargs):
        raise RuntimeError("beklenmeyen hata")

    monkeypatch.setattr("app.api.ledger.compute_cash_radar", boom)
    res = await client.get("/api/v1/ledger/cash-radar", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["unavailable"] and data["unavailable"].startswith("hesaplanamadı")
    assert data["starting_cash_cents"] is None and data["weeks"] == []
    assert data["verdict"]["state"] == "no_balance"
