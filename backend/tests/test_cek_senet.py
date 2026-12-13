"""Çek ve senetler: the owner's entries, their status from data only, per-currency totals, and the radar.

An entry is an open item of instrument `cheque` / `promissory_note`; the cash radar already reads it.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

import pytest_asyncio
from sqlalchemy import select

from app.core.clock import business_today
from app.models.decision import Decision
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.models.organization import OrgMembership
from app.models.user import User
from app.services.cash_radar import compute_cash_radar
from app.services.cek_senet import (
    G_LATER,
    G_MATCHED,
    G_NEXT_30,
    G_OVERDUE,
    G_THIS_WEEK,
    G_UNDATED,
    group_of,
    status_of,
    totals_by_currency,
)
from app.services.reconciliation import settle_from_matches
from tests.api_helpers import PAROLA, bellek_istemcisi, kullanici

URL = "/api/v1/cek-senet"
TODAY = business_today()


def _body(**over):
    body = {
        "instrument": "cheque", "direction": "payable", "counterparty": "Tedarikci AS", "amount_cents": 150_000_00,
        "currency": "TRY", "due_date": (TODAY + timedelta(days=3)).isoformat(),
    }
    body.update(over)
    return body


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _member(client, email: str, org_id: str, role: str) -> dict[str, str]:
    from app.services.auth import create_access_token, hash_password

    async with client._maker() as db:
        user = User(email=email, hashed_password=hash_password(PAROLA), full_name="T", role=role, org_id=org_id)
        db.add(user)
        await db.flush()
        db.add(OrgMembership(org_id=org_id, user_id=user.id, role=role))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(user.id, email, role, token_version=0)}"}


async def _add(client, headers, **over) -> str:
    res = await client.post(URL, headers=headers, json=_body(**over))
    assert res.status_code == 200, res.text
    return res.json()["data"]["id"]


async def _listing(client, headers) -> dict:
    res = await client.get(URL, headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["data"]


async def test_an_entry_is_an_open_item_and_the_owners_statement(client):
    owner, org_id, _ = await kullanici(client, "cek-sahip@example.com")
    item_id = await _add(client, owner, bank="X Bank", number="0012345", note="Mart siparişi")
    async with client._maker() as db:
        item = await db.get(OpenItem, item_id)
        assert (item.instrument, item.direction, item.status, item.currency) == ("cheque", "payable", "open", "TRY")
        assert item.org_id == org_id and item.document_id.startswith("cek:")
        assert item.description == "Banka: X Bank · No: 0012345 · Mart siparişi"
        rows = (await db.execute(select(Decision).where(Decision.target_id == item_id))).scalars().all()
    assert len(rows) == 1
    assert (rows[0].kind, rows[0].target_type, rows[0].outcome) == ("owner_statement", "cek_senet", "entered")
    assert rows[0].after["verification"] == "owner_stated" and rows[0].after["number"] == "0012345"

    data = await _listing(client, owner)
    assert data["can_edit"] is True
    (row,) = data["items"]
    assert (row["status"], row["group"], row["owner_stated"], row["cancellable"]) == ("not_due", "this_week", True, True)


async def test_an_entry_that_leaves_out_what_it_must_state_is_refused_not_guessed(client):
    owner, _, _ = await kullanici(client, "cek-eksik@example.com")
    for missing in ("direction", "currency", "due_date", "amount_cents", "counterparty", "instrument"):
        body = _body()
        del body[missing]
        assert (await client.post(URL, headers=owner, json=body)).status_code == 422, missing
    assert (await client.post(URL, headers=owner, json=_body(currency="TL1"))).status_code == 422
    assert (await client.post(URL, headers=owner, json=_body(amount_cents=0))).status_code == 422
    assert (await client.post(URL, headers=owner, json=_body(counterparty="   "))).status_code == 422
    assert (await _listing(client, owner))["items"] == []


async def test_roles_and_tenants(client):
    owner, org_id, _ = await kullanici(client, "cek-rol@example.com")
    other, _, _ = await kullanici(client, "cek-baska@example.com")
    item_id = await _add(client, owner)
    viewer = await _member(client, "cek-viewer@example.com", org_id, "viewer")
    analyst = await _member(client, "cek-analist@example.com", org_id, "analyst")

    assert (await client.post(URL, json=_body())).status_code in (401, 403)
    assert (await client.post(f"{URL}/{item_id}/iptal", json={"reason": "x"})).status_code in (401, 403)
    for who in (viewer, analyst):
        assert (await client.post(URL, headers=who, json=_body())).status_code == 403
        assert (await client.post(f"{URL}/{item_id}/iptal", headers=who, json={"reason": "x"})).status_code == 403
    # A read-only member is not admitted to this list (it is not on the viewer allowlist): 403, not an empty list.
    assert (await client.get(URL, headers=viewer)).status_code == 403
    assert (await _listing(client, analyst))["can_edit"] is False

    # Another company sees nothing and cannot cancel it: 404, and nothing changes.
    assert (await _listing(client, other))["items"] == []
    assert (await client.post(f"{URL}/{item_id}/iptal", headers=other, json={"reason": "x"})).status_code == 404
    assert (await client.post(f"{URL}/yok/iptal", headers=owner, json={"reason": "x"})).status_code == 404
    assert len((await _listing(client, owner))["items"]) == 1


def test_the_list_is_not_on_the_viewer_allowlist():
    from app.api.viewer_scope import VIEWER_READ_ROUTES

    assert not [r for r in VIEWER_READ_ROUTES if "cek-senet" in r]


async def test_cancel_needs_a_reason_leaves_the_record_and_leaves_the_radar(client):
    owner, org_id, _ = await kullanici(client, "cek-iptal@example.com")
    item_id = await _add(client, owner)
    assert (await client.post(f"{URL}/{item_id}/iptal", headers=owner, json={"reason": "  "})).status_code == 409
    assert (await client.post(f"{URL}/{item_id}/iptal", headers=owner, json={})).status_code == 422
    res = await client.post(f"{URL}/{item_id}/iptal", headers=owner, json={"reason": "Yanlış girildi"})
    assert res.status_code == 200
    assert (await _listing(client, owner))["items"] == []
    assert (await client.post(f"{URL}/{item_id}/iptal", headers=owner, json={"reason": "tekrar"})).status_code == 404

    async with client._maker() as db:
        rows = (await db.execute(select(Decision).where(Decision.target_id == item_id).order_by(Decision.decided_at))).scalars().all()
        radar = await compute_cash_radar(db, org_id, anchor_date=TODAY)
    assert sorted(r.outcome for r in rows) == ["cancelled", "entered"]
    cancelled = next(r for r in rows if r.outcome == "cancelled")
    assert cancelled.reason == "Yanlış girildi" and cancelled.before["counterparty"] == "Tedarikci AS"
    assert sum(w.outflow_cents for w in radar.weeks) == 0


async def test_an_invoice_or_a_matched_entry_cannot_be_cancelled_here(client):
    owner, org_id, _ = await kullanici(client, "cek-kilit@example.com")
    async with client._maker() as db:
        inv = OpenItem(org_id=org_id, direction="payable", instrument="invoice", document_id="inv-1", counterparty="A",
                       amount_cents=100, currency="TRY", issue_date=TODAY, due_date=TODAY, status="open")
        db.add(inv)
        await db.commit()
        inv_id = inv.id
    assert (await client.post(f"{URL}/{inv_id}/iptal", headers=owner, json={"reason": "x"})).status_code == 409

    item_id = await _add(client, owner)
    async with client._maker() as db:
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id=str(uuid.uuid4()), amount_cents=150_000_00,
                             method="amount_only", status="proposed", matched_on=TODAY))
        await db.commit()
    res = await client.post(f"{URL}/{item_id}/iptal", headers=owner, json={"reason": "x"})
    assert res.status_code == 409
    row = (await _listing(client, owner))["items"][0]
    assert row["has_proposed_match"] is True and row["cancellable"] is False and row["status"] == "not_due"


async def test_status_and_group_come_from_the_due_day_and_confirmed_matches_only():
    def item(due):
        return OpenItem(due_date=due, status="open")

    assert status_of(item(TODAY + timedelta(days=1)), TODAY, False) == "not_due"
    assert status_of(item(TODAY), TODAY, False) == "due_today"
    assert status_of(item(TODAY - timedelta(days=1)), TODAY, False) == "overdue_unmatched"
    assert status_of(item(None), TODAY, False) == "no_due_date"
    assert status_of(item(TODAY - timedelta(days=9)), TODAY, True) == "matched"
    for days, group in ((-1, G_OVERDUE), (0, G_THIS_WEEK), (6, G_THIS_WEEK), (7, G_NEXT_30), (30, G_NEXT_30), (31, G_LATER)):
        assert group_of(item(TODAY + timedelta(days=days)), TODAY, False) == group, days
    assert group_of(item(None), TODAY, False) == G_UNDATED
    assert group_of(item(TODAY + timedelta(days=2)), TODAY, True) == G_MATCHED


async def test_a_proposed_bank_match_is_not_a_match_but_a_confirmed_one_is(client):
    owner, org_id, _ = await kullanici(client, "cek-banka@example.com")
    past = (TODAY - timedelta(days=2)).isoformat()
    late = await _add(client, owner, due_date=past)
    paid = await _add(client, owner, due_date=past, counterparty="Odenen AS", amount_cents=5_000_00)
    async with client._maker() as db:
        db.add(OpenItemMatch(org_id=org_id, open_item_id=late, ledger_row_id=str(uuid.uuid4()), amount_cents=150_000_00,
                             method="amount_only", status="proposed", matched_on=TODAY))
        db.add(OpenItemMatch(org_id=org_id, open_item_id=paid, ledger_row_id=str(uuid.uuid4()), amount_cents=5_000_00,
                             method="counterparty_and_amount", status="confirmed", matched_on=TODAY - timedelta(days=1)))
        await db.flush()
        await settle_from_matches(db, [paid])
        await db.commit()

    by_id = {r["id"]: r for r in (await _listing(client, owner))["items"]}
    assert (by_id[late]["status"], by_id[late]["group"], by_id[late]["matched_on"]) == ("overdue_unmatched", "overdue", None)
    assert by_id[late]["has_proposed_match"] is True
    assert (by_id[paid]["status"], by_id[paid]["group"]) == ("matched", "matched")
    assert by_id[paid]["matched_on"] == (TODAY - timedelta(days=1)).isoformat()


async def test_totals_are_per_direction_and_per_currency_never_summed_across(client):
    owner, _, _ = await kullanici(client, "cek-toplam@example.com")
    await _add(client, owner, amount_cents=100_00)
    await _add(client, owner, amount_cents=200_00)
    await _add(client, owner, amount_cents=999_00, currency="USD")
    await _add(client, owner, direction="receivable", amount_cents=50_00, instrument="promissory_note")
    totals = {(t["direction"], t["currency"]): (t["count"], t["amount_cents"]) for t in (await _listing(client, owner))["totals"]}
    assert totals == {
        ("payable", "TRY"): (2, 300_00), ("payable", "USD"): (1, 999_00), ("receivable", "TRY"): (1, 50_00),
    }
    assert totals_by_currency([]) == []


async def test_the_cash_radar_already_counts_an_entry_so_nothing_is_added_twice(client):
    owner, org_id, _ = await kullanici(client, "cek-radar@example.com")
    async with client._maker() as db:
        before = await compute_cash_radar(db, org_id, anchor_date=TODAY)
    assert "Çek ve senetler" in before.not_included

    await _add(client, owner, amount_cents=40_000_00, due_date=(TODAY + timedelta(days=3)).isoformat())
    await _add(client, owner, direction="receivable", instrument="promissory_note", amount_cents=7_000_00,
               due_date=(TODAY + timedelta(days=10)).isoformat())
    await _add(client, owner, amount_cents=5_00, currency="USD")
    async with client._maker() as db:
        after = await compute_cash_radar(db, org_id, anchor_date=TODAY)
    assert "Çek ve senetler" not in after.not_included
    assert [(p["instrument"], p["amount_cents"]) for p in after.weeks[0].payables] == [("cheque", 40_000_00)]
    assert [(r["instrument"], r["amount_cents"]) for r in after.weeks[1].receivables] == [("promissory_note", 7_000_00)]
    # A different currency is listed, never converted into the radar's.
    assert after.other_currency_items == 1
    ids = {e["id"] for w in after.weeks for e in w.payables + w.receivables}
    page = {r["id"] for r in (await _listing(client, owner))["items"] if r["currency"] == "TRY"}
    assert page <= ids and len(page) == 2
