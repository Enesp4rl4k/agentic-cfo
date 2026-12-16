"""One rule for a stale balance: a second account's old balance is not today's cash, and a route from an old
statement says nothing about this week (`services.radar_verdict`, `bank_accounts.split_stale`).

The owner's case: a current statement of 15 December (₺528.578) next to an Akbank statement of 24 March
(₺5.975.960). The radar said ₺6.504.538 "15 Aralık ekstresine göre kasa" and that the cash does not go below zero.
"""
from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.config import get_settings
from app.services.bank_accounts import split_stale
from app.services.briefing_delivery import collect_facts
from app.services.cash_radar import compute_cash_radar
from app.services.monday_briefing import assemble_monday_briefing
from app.services.morning_brief import build_facts, facts_lines, template_brief
from app.services.radar_verdict import (
    CLEAR,
    GAP,
    NO_BALANCE,
    STALE,
    cash_verdict,
    may_state_cash,
    stale_sentence,
)
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement_meta as _stmt
from tests.radar_helpers import upload
from tests.test_radar_basis import _open_item

TODAY = date(2026, 12, 16)
IBAN_1, IBAN_2 = "iban:TR000000000000000000000001", "iban:TR000000000000000000000002"
STALE_SENTENCE = "Son ekstre 24 Mart 2026 — 267 gün önce. Bu haftanın nakit durumu bu veriyle söylenemez."


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _account(client, org_id: str, name: str, iban: str, end: str, closing: int) -> None:
    await upload(client, org_id, meta=_stmt(f"{end[:8]}01", end, closing, closing, identity=iban), filename=name)


async def _radar(client, org_id: str, anchor: date = TODAY):
    async with client._maker() as db:
        return await compute_cash_radar(db, org_id, anchor_date=anchor)


def test_the_limit_is_the_one_the_radar_already_uses() -> None:
    assert get_settings().radar_balance_stale_after_days == 7
    fresh = {"as_of": "2026-12-15", "name": "a"}
    edge = {"as_of": "2026-12-08", "name": "b"}      # exactly 7 days behind: still current
    past = {"as_of": "2026-12-07", "name": "c"}      # 8 days behind: stale
    assert split_stale([fresh, edge, past], 7) == ([fresh, edge], [past])
    assert split_stale([], 7) == ([], [])


def test_the_verdict_has_four_states_and_only_gap_and_clear_may_state_cash() -> None:
    class Opening:
        def __init__(self, stale: bool) -> None:
            self.stale, self.as_of, self.age_days = stale, "2026-03-24", 267

    assert cash_verdict(None, None, None)["state"] == NO_BALANCE
    assert cash_verdict(1, Opening(False), None)["state"] == CLEAR
    assert cash_verdict(1, Opening(False), object())["state"] == GAP
    stale = cash_verdict(1, Opening(True), object())
    assert stale["state"] == STALE and stale["text"] == STALE_SENTENCE and stale_sentence("2026-03-24", 267) == STALE_SENTENCE
    assert [may_state_cash(v) for v in (cash_verdict(None, None, None), stale, cash_verdict(1, Opening(False), None))] == [False, False, True]


async def test_a_fresh_account_and_a_stale_one_only_the_fresh_one_is_summed_and_the_stale_one_is_listed(client) -> None:
    _, org_id, _ = await kullanici(client, "rv1@example.com")
    await _account(client, org_id, "garanti.csv", IBAN_1, "2026-12-15", 528_578_00)
    await _account(client, org_id, "banka_akbank_csv.csv", IBAN_2, "2026-03-24", 5_975_960_13)
    radar = await _radar(client, org_id)
    assert radar.starting_cash_cents == 528_578_00 and radar.opening_cash.balance_cents == 528_578_00
    assert [a["name"] for a in radar.opening_cash.accounts] == ["garanti.csv"]
    (old,) = radar.opening_cash.left_out
    assert (old["name"], old["as_of"], old["balance_cents"], old["age_days"]) == ("banka_akbank_csv.csv", "2026-03-24", 5_975_960_13, 267)
    assert radar.verdict["state"] in (CLEAR, GAP)
    # Not added anywhere else either: the runway's accounts are the current one's alone.
    assert [a["name"] for a in radar.runway["accounts"]] == ["garanti.csv"]


async def test_two_current_accounts_are_summed_and_nothing_is_listed_apart(client) -> None:
    _, org_id, _ = await kullanici(client, "rv2@example.com")
    await _account(client, org_id, "garanti.csv", IBAN_1, "2026-12-15", 528_578_00)
    await _account(client, org_id, "akbank.csv", IBAN_2, "2026-12-10", 100_000_00)
    radar = await _radar(client, org_id)
    assert radar.starting_cash_cents == 628_578_00 and radar.opening_cash.left_out == []
    assert len(radar.opening_cash.accounts) == 2


async def test_every_account_stale_there_is_no_verdict_and_the_gap_is_not_stated(client) -> None:
    _, org_id, _ = await kullanici(client, "rv3@example.com")
    await _account(client, org_id, "banka_akbank_csv.csv", IBAN_2, "2026-03-24", 10_000_00)
    await _open_item(client, org_id, "payable", date(2026, 12, 18), 500_000_00, "F-1")   # would be a gap on that balance
    radar = await _radar(client, org_id)
    assert radar.verdict["state"] == STALE and radar.verdict["text"] == STALE_SENTENCE
    assert radar.opening_cash.stale and radar.shortfall is not None  # the arithmetic is still there for the table; the verdict is not


async def test_the_api_carries_the_verdict_and_the_left_out_accounts(client) -> None:
    headers, org_id, _ = await kullanici(client, "rv4@example.com")
    await _account(client, org_id, "garanti.csv", IBAN_1, "2026-12-15", 528_578_00)
    await _account(client, org_id, "banka_akbank_csv.csv", IBAN_2, "2026-03-24", 5_975_960_13)
    data = (await client.get("/api/v1/ledger/cash-radar?anchor_date=2026-12-16", headers=headers)).json()["data"]
    assert data["verdict"]["state"] in ("clear", "gap")
    assert data["starting_cash_cents"] == 528_578_00
    assert [a["name"] for a in data["opening_cash"]["left_out"]] == ["banka_akbank_csv.csv"]


async def test_the_monday_briefing_says_what_is_missing_not_a_week_end_balance_or_a_gap_action(client) -> None:
    _, org_id, _ = await kullanici(client, "rv5@example.com")
    await _account(client, org_id, "banka_akbank_csv.csv", IBAN_2, "2026-03-24", 10_000_00)
    await _open_item(client, org_id, "payable", date(2026, 12, 18), 500_000_00, "F-1")
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=TODAY)
    assert briefing.sentence_radar.startswith(STALE_SENTENCE)
    assert "tahmini hafta sonu bakiyesi" not in briefing.full_text
    assert "güncel ekstreyi yükleyin" in briefing.sentence_action
    assert briefing.action_type == "none" or "açık" not in briefing.action_title.lower()


async def test_the_morning_brief_states_no_gap_and_no_week_end_balance_from_an_old_statement(client) -> None:
    _, org_id, _ = await kullanici(client, "rv6@example.com")
    await _account(client, org_id, "banka_akbank_csv.csv", IBAN_2, "2026-03-24", 10_000_00)
    await _open_item(client, org_id, "payable", date(2026, 12, 18), 500_000_00, "F-1")
    async with client._maker() as db:
        facts = await build_facts(db, org_id, job_count=0, critical_count=0, high_count=0, today=TODAY)
    lines = facts_lines(facts)
    assert STALE_SENTENCE in lines
    assert facts.shortfall_cents is None and facts.week_end_balance_cents is None
    text = template_brief(facts)
    assert "açığa düşebileceğini" not in text and STALE_SENTENCE in text


async def test_a_current_statement_keeps_the_ordinary_verdict_in_every_surface(client) -> None:
    _, org_id, _ = await kullanici(client, "rv7@example.com")
    await _account(client, org_id, "garanti.csv", IBAN_1, "2026-12-15", 528_578_00)
    radar = await _radar(client, org_id)
    assert radar.verdict["state"] == CLEAR and radar.verdict["text"] is None
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=TODAY)
        facts = await build_facts(db, org_id, job_count=0, critical_count=0, high_count=0, today=TODAY)
    assert "Son ekstre" not in briefing.full_text and not facts.stale_line


async def test_the_held_mail_records_no_week_end_balance_from_an_old_statement(client) -> None:
    _, org_id, _ = await kullanici(client, "rv8@example.com")
    await _account(client, org_id, "banka_akbank_csv.csv", IBAN_2, "2026-03-24", 10_000_00)
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=TODAY)
        facts = await collect_facts(db, org_id, briefing, anchor_date=TODAY, data_date=TODAY)
    assert facts["end_balance_cents"] is None and facts["opening_as_of"] == "2026-03-24"
