"""Prova 10 bulgu 1: a cheque the owner entered is not in today's balance and is in the route, if collected."""

from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.models.open_item import OpenItem
from app.services.cash_radar import compute_cash_radar
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import BURN, statement_meta, upload

ANCHOR = date(2026, 4, 6)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _company(client, tag: str, *, payable_cents: int, cheque_cents: int = 0, direction: str = "receivable") -> str:
    _, org_id, _ = await kullanici(client, f"{tag}@example.com")
    await upload(client, org_id, *BURN, filename="ekstre.pdf", meta=statement_meta("2026-01-01", "2026-03-31", 170_000_00, 120_000_00))
    async with client._maker() as db:
        db.add(OpenItem(org_id=org_id, direction="payable", instrument="invoice", document_id="T-1", counterparty="Tedarikçi",
                        amount_cents=payable_cents, issue_date=date(2026, 4, 1), due_date=date(2026, 4, 20), status="open"))
        if cheque_cents:
            db.add(OpenItem(org_id=org_id, direction=direction, instrument="cheque", document_id="C-1", counterparty="Demir Yapı",
                            amount_cents=cheque_cents, issue_date=date(2026, 4, 1), due_date=date(2026, 4, 25), status="open"))
        await db.commit()
    return org_id


async def _radar(client, org_id):
    async with client._maker() as db:
        return await compute_cash_radar(db, org_id, anchor_date=ANCHOR)


async def test_an_entered_cheque_is_not_in_the_balance_and_is_in_its_due_week_apart_from_the_rest(client):
    org_id = await _company(client, "c1", payable_cents=200_000_00, cheque_cents=50_000_00)
    radar = await _radar(client, org_id)
    assert radar.starting_cash_cents == 120_000_00  # today's balance: the bank's, not the cheque's
    week = next(w for w in radar.weeks if w.cheque_inflow_cents)
    assert (week.week, week.cheque_inflow_cents, week.inflow_cents) == (3, 50_000_00, 50_000_00)
    assert [r["instrument"] for r in week.receivables] == ["cheque"]
    assert week.end_balance_cents - week.end_balance_without_cheques_cents == 50_000_00
    assert radar.weeks[0].end_balance_without_cheques_cents == radar.weeks[0].end_balance_cents
    assert radar.inflow_scope["cheque_count"] == 1
    assert "yalnız tahsil edilirse sayılır" in radar.inflow_scope["cheque_line"]
    assert "sizin girdiğiniz çekler" in radar.inflow_scope["statement"]


async def test_a_lowest_balance_that_rests_on_the_cheque_says_so_and_names_the_figure_without_it(client):
    org_id = await _company(client, "c2", payable_cents=200_000_00, cheque_cents=50_000_00)
    radar = await _radar(client, org_id)
    route = radar.cheque_route
    assert route is not None
    assert route["lowest_depends"] and route["phrase"] == "çek tahsil edilirse"
    assert route["lowest_cents_without"] == radar.shortfall.shortfall_cents * -1 - 50_000_00
    assert not route["gap_depends"]  # the route is below zero with and without the cheque, in the same week


async def test_a_route_that_is_clear_only_if_the_cheque_is_collected_is_marked_as_depending_on_it(client):
    org_id = await _company(client, "c3", payable_cents=40_000_00, cheque_cents=50_000_00)
    radar = await _radar(client, org_id)
    assert radar.shortfall is None  # with the cheque the route stays above zero ...
    route = radar.cheque_route
    assert route is not None and route["gap_depends"] and route["gap_week_without"] == 11  # ... without it, week 11 is below


async def test_a_route_without_any_cheque_carries_no_cheque_block_and_no_cheque_sentence(client):
    org_id = await _company(client, "c4", payable_cents=200_000_00)
    radar = await _radar(client, org_id)
    assert radar.cheque_route is None
    assert radar.inflow_scope["cheque_line"] is None
    assert all(w.end_balance_without_cheques_cents == w.end_balance_cents for w in radar.weeks)


async def test_a_cheque_we_gave_stays_an_outflow_in_its_week_and_never_asks_for_collection(client):
    org_id = await _company(client, "c5", payable_cents=10_000_00, cheque_cents=30_000_00, direction="payable")
    radar = await _radar(client, org_id)
    route = radar.cheque_route
    assert route is not None
    assert (route["received_cents"], route["given_cents"]) == (0, 30_000_00)
    assert not (route["gap_depends"] or route["lowest_depends"] or route["end_depends"])
    week = next(w for w in radar.weeks if w.cheque_outflow_cents)
    assert (week.cheque_outflow_cents, week.cheque_inflow_cents) == (30_000_00, 0)
    assert week.end_balance_cents == week.end_balance_without_cheques_cents  # a given cheque is not optional
