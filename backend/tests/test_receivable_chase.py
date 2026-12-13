"""The owner's "Aradım" mark on an overdue receivable: a statement kept in the decision record.

It is tied to the organisation and the open item, it can be taken back, and it never changes a cash number or an
expected date of the radar.
"""
from __future__ import annotations

from datetime import date

import pytest_asyncio
from sqlalchemy import select

from app.models.decision import Decision
from app.models.open_item import OpenItem
from app.models.organization import OrgMembership
from app.models.user import User
from app.services.cash_radar import compute_cash_radar
from tests.api_helpers import PAROLA, bellek_istemcisi, kullanici

ANCHOR = date(2025, 1, 1)
CHASES = "/api/v1/ledger/receivable-chases"


def _chase(item_id: str) -> str:
    return f"/api/v1/ledger/open-items/{item_id}/chase"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _item(client, org_id: str, **over) -> str:
    fields = {
        "org_id": org_id, "direction": "receivable", "instrument": "invoice", "document_id": f"inv-{over.get('n', 1)}",
        "counterparty": "Musteri AS", "amount_cents": 100_000_00, "paid_cents": 0, "currency": "TRY",
        "issue_date": date(2024, 11, 1), "due_date": date(2024, 12, 1), "status": "open",
    }
    fields.update({k: v for k, v in over.items() if k != "n"})
    async with client._maker() as db:
        row = OpenItem(**fields)
        db.add(row)
        await db.commit()
        return row.id


async def _member(client, email: str, org_id: str, role: str) -> dict[str, str]:
    from app.services.auth import create_access_token, hash_password

    async with client._maker() as db:
        user = User(email=email, hashed_password=hash_password(PAROLA), full_name="T", role=role, org_id=org_id)
        db.add(user)
        await db.flush()
        db.add(OrgMembership(org_id=org_id, user_id=user.id, role=role))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(user.id, email, role, token_version=0)}"}


async def test_mark_note_and_undo_leave_a_line_of_statements(client):
    owner, org_id, _ = await kullanici(client, "chase-sahip@example.com")
    item = await _item(client, org_id)
    assert (await client.get(CHASES, headers=owner)).json()["data"] == {"can_mark": True, "marks": [], "customer_delays": []}

    put = await client.put(_chase(item), headers=owner, json={"note": "  Salı günü aradım  "})
    assert put.status_code == 200 and put.json()["data"]["note"] == "Salı günü aradım"
    marks = (await client.get(CHASES, headers=owner)).json()["data"]["marks"]
    assert [(m["open_item_id"], m["note"]) for m in marks] == [(item, "Salı günü aradım")]
    assert len(marks[0]["chased_on"]) == 10

    # Marking again replaces the note; it does not add a second standing mark.
    assert (await client.put(_chase(item), headers=owner, json={})).status_code == 200
    marks = (await client.get(CHASES, headers=owner)).json()["data"]["marks"]
    assert [(m["open_item_id"], m["note"]) for m in marks] == [(item, None)]

    assert (await client.delete(_chase(item), headers=owner)).status_code == 200
    assert (await client.get(CHASES, headers=owner)).json()["data"]["marks"] == []
    assert (await client.delete(_chase(item), headers=owner)).status_code == 409   # nothing to take back

    # The record keeps all of it, as a chain: chased, chased, withdrawn; the owner's word, not proof.
    async with client._maker() as db:
        rows = (await db.execute(select(Decision).where(Decision.target_id == item).order_by(Decision.decided_at))).scalars().all()
    assert sorted(r.outcome for r in rows) == ["chase_withdrawn", "chased", "chased"]
    assert all(r.kind == "owner_statement" and r.after == {"verification": "owner_stated"} for r in rows)

    # And it can be marked again after the undo.
    assert (await client.put(_chase(item), headers=owner, json={"note": "yine"})).status_code == 200
    assert len((await client.get(CHASES, headers=owner)).json()["data"]["marks"]) == 1


async def test_another_organisations_item_is_not_there_for_you(client):
    owner, org_id, _ = await kullanici(client, "chase-a@example.com")
    other, _, _ = await kullanici(client, "chase-b@example.com")
    item = await _item(client, org_id)
    assert (await client.put(_chase(item), headers=other, json={})).status_code == 404
    assert (await client.delete(_chase(item), headers=other)).status_code == 404
    assert (await client.put(_chase("no-such-item"), headers=owner, json={})).status_code == 404
    await client.put(_chase(item), headers=owner, json={"note": "gizli not"})
    assert (await client.get(CHASES, headers=other)).json()["data"]["marks"] == []
    assert "gizli not" not in (await client.get(CHASES, headers=other)).text
    async with client._maker() as db:   # the refused attempts left nothing behind
        rows = (await db.execute(select(Decision).where(Decision.target_id == item))).scalars().all()
    assert len(rows) == 1


async def test_only_an_open_receivable_can_be_marked_and_the_note_is_short(client):
    owner, org_id, _ = await kullanici(client, "chase-kural@example.com")
    payable = await _item(client, org_id, direction="payable", n=2)
    settled = await _item(client, org_id, status="settled", n=3)
    ok = await _item(client, org_id, n=4)
    assert (await client.put(_chase(payable), headers=owner, json={})).status_code == 409
    assert (await client.put(_chase(settled), headers=owner, json={})).status_code == 409
    assert (await client.put(_chase(ok), headers=owner, json={"note": "x" * 201})).status_code == 422


async def test_a_reader_sees_no_marks_and_cannot_make_one(client):
    owner, org_id, _ = await kullanici(client, "chase-rol@example.com")
    item = await _item(client, org_id)
    await client.put(_chase(item), headers=owner, json={"note": "arandı"})
    viewer = await _member(client, "chase-viewer@example.com", org_id, "viewer")
    assert (await client.get(CHASES, headers=viewer)).json()["data"] == {"can_mark": False, "marks": [], "customer_delays": []}
    assert (await client.put(_chase(item), headers=viewer, json={})).status_code == 403
    assert (await client.delete(_chase(item), headers=viewer)).status_code == 403


async def test_the_mark_changes_no_radar_number_and_no_expected_date(client):
    owner, org_id, _ = await kullanici(client, "chase-radar@example.com")
    item = await _item(client, org_id)
    await _item(client, org_id, n=5, due_date=date(2025, 1, 10))   # one in the weeks too
    async with client._maker() as db:
        before = (await compute_cash_radar(db, org_id, anchor_date=ANCHOR)).to_dict()
    assert [r["id"] for r in before["overdue_receivables"]] == [item]

    assert (await client.put(_chase(item), headers=owner, json={"note": "aradım"})).status_code == 200
    async with client._maker() as db:
        marked = (await compute_cash_radar(db, org_id, anchor_date=ANCHOR)).to_dict()
        row = await db.get(OpenItem, item)
        assert (row.paid_cents, row.status, row.due_date) == (0, "open", date(2024, 12, 1))
    assert marked == before

    assert (await client.delete(_chase(item), headers=owner)).status_code == 200
    async with client._maker() as db:
        assert (await compute_cash_radar(db, org_id, anchor_date=ANCHOR)).to_dict() == before
