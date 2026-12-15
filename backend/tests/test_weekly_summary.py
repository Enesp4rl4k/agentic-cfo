"""Haftalık özet çıktısı: the record that a summary was prepared (who, when, which sections), and its list.

It is a statement that paper was prepared, kept in the decision record. It never says the paper was sent, it is
tied to the caller's own organisation, and a read-only member prints without writing anything.
"""
from __future__ import annotations

import pytest_asyncio
from sqlalchemy import select

from app.models.decision import Decision
from app.models.organization import OrgMembership
from app.models.user import User
from app.services.weekly_summary import SECTION_IDS
from tests.api_helpers import PAROLA, bellek_istemcisi, kullanici

URL = "/api/v1/weekly-summary/prepared"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _member(client, email: str, org_id: str, role: str) -> dict[str, str]:
    from app.services.auth import create_access_token, hash_password

    async with client._maker() as db:
        user = User(email=email, hashed_password=hash_password(PAROLA), full_name="Üye", role=role, org_id=org_id)
        db.add(user)
        await db.flush()
        db.add(OrgMembership(org_id=org_id, user_id=user.id, role=role))
        await db.commit()
    return {"Authorization": f"Bearer {create_access_token(user.id, email, role, token_version=0)}"}


def _body(hidden: tuple[str, ...] = ()) -> dict[str, list[str]]:
    return {"included": [s for s in SECTION_IDS if s not in hidden], "hidden": list(hidden)}


async def test_preparing_records_who_when_and_which_sections(client):
    owner, org_id, _ = await kullanici(client, "ozet-sahip@example.com")
    assert (await client.get(URL, headers=owner)).json()["data"] == {"can_read": True, "rows": []}

    made = await client.post(URL, headers=owner, json=_body(("overdue", "cash")))
    assert made.status_code == 200
    data = made.json()["data"]
    assert data["hidden"] == ["cash", "overdue"] and "cash" not in data["included"]  # the sheet's own order
    assert data["prepared_at"].endswith("+00:00")

    rows = (await client.get(URL, headers=owner)).json()["data"]["rows"]
    assert [(r["id"], r["hidden"], r["prepared_by"]) for r in rows] == [(data["id"], ["cash", "overdue"], "T")]
    async with client._maker() as db:
        stored = (await db.execute(select(Decision).where(Decision.id == data["id"]))).scalar_one()
    assert (stored.kind, stored.outcome, stored.decided_via, stored.org_id) == ("summary_prepared", "prepared", "human", org_id)
    assert stored.after and stored.after["hidden"] == ["cash", "overdue"]
    assert "sent" not in str(stored.outcome) and "shared" not in str(stored.outcome)


async def test_the_record_says_whether_party_names_were_hidden(client):
    owner, _, _ = await kullanici(client, "ozet-adlar@example.com")
    plain = (await client.post(URL, headers=owner, json=_body())).json()["data"]
    masked = (await client.post(URL, headers=owner, json={**_body(), "names_hidden": True})).json()["data"]
    assert (plain["names_hidden"], masked["names_hidden"]) == (False, True)
    rows = {r["id"]: r["names_hidden"] for r in (await client.get(URL, headers=owner)).json()["data"]["rows"]}
    assert rows == {plain["id"]: False, masked["id"]: True}
    async with client._maker() as db:
        stored = (await db.execute(select(Decision).where(Decision.id == masked["id"]))).scalar_one()
    assert stored.after and stored.after["names_hidden"] is True


async def test_a_section_the_sheet_does_not_have_or_a_missing_one_is_refused(client):
    owner, _, _ = await kullanici(client, "ozet-red@example.com")
    unknown = {"included": [*SECTION_IDS[:-1], "uydurma"], "hidden": []}
    assert (await client.post(URL, headers=owner, json=unknown)).status_code == 422
    assert (await client.post(URL, headers=owner, json={"included": ["cash"], "hidden": []})).status_code == 422  # the rest is not accounted for
    assert (await client.post(URL, headers=owner, json={"included": list(SECTION_IDS), "hidden": ["cash"]})).status_code == 422  # twice
    assert (await client.get(URL, headers=owner)).json()["data"]["rows"] == []


async def test_a_read_only_member_neither_writes_nor_reads_the_list(client):
    owner, org_id, _ = await kullanici(client, "ozet-izleyici-sahip@example.com")
    await client.post(URL, headers=owner, json=_body())
    analyst = await _member(client, "ozet-analist@example.com", org_id, "analyst")
    assert (await client.post(URL, headers=analyst, json=_body())).status_code == 403
    assert (await client.get(URL, headers=analyst)).json()["data"] == {"can_read": False, "rows": []}
    viewer = await _member(client, "ozet-izleyici@example.com", org_id, "viewer")
    assert (await client.post(URL, headers=viewer, json=_body())).status_code == 403
    assert (await client.get(URL, headers=viewer)).status_code == 403  # not on the viewer's read list


async def test_another_company_never_sees_the_preparations(client):
    owner, _, _ = await kullanici(client, "ozet-bir@example.com")
    other, _, _ = await kullanici(client, "ozet-iki@example.com")
    await client.post(URL, headers=owner, json=_body())
    assert len((await client.get(URL, headers=owner)).json()["data"]["rows"]) == 1
    assert (await client.get(URL, headers=other)).json()["data"]["rows"] == []
