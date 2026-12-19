"""Prova 11 bulgu 1: one first-gap week and one lowest point for every screen, given cheques included.

A company with a received and a given cheque: the radar (headline, weekly table, "ilk açık" box), the briefing (the logbook
sentence and the action card) and the cheque block all name the same week and the same lowest point. The given cheque is
an outflow in its due week, in every one of them.
"""

from __future__ import annotations

import re
from datetime import date

import pytest_asyncio

from app.models.open_item import OpenItem
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import BURN, statement_meta, upload

ANCHOR = "2026-04-06"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _company(client, tag: str, *, given: bool) -> dict[str, str]:
    headers, org_id, _ = await kullanici(client, f"{tag}@example.com")
    await upload(client, org_id, *BURN, filename="ekstre.pdf", meta=statement_meta("2026-01-01", "2026-03-31", 170_000_00, 120_000_00))
    async with client._maker() as db:
        db.add(OpenItem(org_id=org_id, direction="payable", instrument="invoice", document_id="T-1", counterparty="Tedarikçi",
                        amount_cents=75_000_00, issue_date=date(2026, 4, 1), due_date=date(2026, 4, 12), status="open"))
        db.add(OpenItem(org_id=org_id, direction="receivable", instrument="cheque", document_id="C-1", counterparty="Demir Yapı",
                        amount_cents=50_000_00, issue_date=date(2026, 4, 1), due_date=date(2026, 4, 25), status="open"))
        if given:
            db.add(OpenItem(org_id=org_id, direction="payable", instrument="cheque", document_id="C-2", counterparty="Kırtasiye",
                            amount_cents=20_000_00, issue_date=date(2026, 4, 1), due_date=date(2026, 5, 11), status="open"))
        await db.commit()
    return headers


async def _surfaces(client, headers) -> dict:
    radar = (await client.get("/api/v1/ledger/cash-radar", params={"anchor_date": ANCHOR}, headers=headers)).json()["data"]
    brief = (await client.get("/api/v1/briefing/monday", params={"anchor_date": ANCHOR}, headers=headers)).json()["data"]
    gap = radar["shortfall"]
    weeks = radar["weeks"]
    first_below = next((w["week"] for w in weeks if w["end_balance_cents"] < 0), None)
    lowest = min(weeks, key=lambda w: w["end_balance_cents"])
    return {
        "radar": radar, "brief": brief, "gap": gap, "first_below": first_below, "lowest": lowest,
        "sentence_week": int(m.group(1)) if (m := re.search(r"ilk açık (\d+)\. hafta", brief["sentence_action"])) else None,
    }


async def test_every_surface_names_the_same_first_gap_week_and_lowest_point_with_received_and_given_cheques(client):
    headers = await _company(client, "h1", given=True)
    s = await _surfaces(client, headers)
    gap = s["gap"]
    # headline / red box / weekly table: the radar's own weeks
    assert gap["week"] == s["first_below"]
    assert gap["shortfall_cents"] == -s["lowest"]["end_balance_cents"] and gap["lowest_week"] == s["lowest"]["week"]
    # logbook sentence and action card: the same week
    assert s["sentence_week"] == gap["week"]
    assert s["brief"]["action_detail"].startswith(f"{gap['week']}. hafta")
    # the cheque block compares routes with the same weeks
    assert s["radar"]["cheque_route"]["given_cents"] == 20_000_00 and s["radar"]["cheque_route"]["received_cents"] == 50_000_00


async def test_the_given_cheque_is_an_outflow_in_its_due_week_in_the_route_the_screens_share(client):
    with_given = await _surfaces(client, await _company(client, "h2", given=True))
    without = await _surfaces(client, await _company(client, "h3", given=False))
    week = next(w for w in with_given["radar"]["weeks"] if w["cheque_outflow_cents"])
    assert (week["week"], week["cheque_outflow_cents"], week["outflow_cents"] >= 20_000_00) == (6, 20_000_00, True)
    before = next(w for w in without["radar"]["weeks"] if w["week"] == 6)
    assert before["end_balance_cents"] - week["end_balance_cents"] == 20_000_00
    # the given cheque makes the route no better, never later: the first gap does not move to a later week because of it
    assert with_given["gap"]["week"] <= (without["gap"]["week"] if without["gap"] else 99)
    assert with_given["gap"]["shortfall_cents"] >= (without["gap"]["shortfall_cents"] if without["gap"] else 0)
