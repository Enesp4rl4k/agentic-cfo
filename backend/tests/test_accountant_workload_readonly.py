"""The accountant the owner invites (read-only `viewer`) finds that company on their work list, and nothing else.

"Invite your accountant" hands out `viewer`; the work list used to read only `smmm` memberships and was closed to
viewers, so the invited accountant never saw the company. The list now reads every membership of the CALLER.
The rest of this module is about what must not come with it: no other company, no write, nothing but counts and
dates, and nothing at all once the membership is taken away. All data is invented.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.api.access import WRITER_ROLES
from app.models.analysis_job import AnalysisJob, JobStatus
from app.models.canonical_transaction import CanonicalTransaction
from app.models.donem_kilidi import DonemKilidi
from app.models.held_transaction import PENDING, HeldTransaction
from app.models.organization import Organization
from app.services import accountant, mail_capability
from tests.api_helpers import PAROLA, bellek_istemcisi, kullanici

P = "/api/v1"
WORKLOAD = f"{P}/smmm/workload"
ROW_KEYS = {
    "org_id", "name", "role", "read_only", "open_rows", "last_bank_movement_on", "last_upload_on",
    "pending_onay", "month_to_close", "briefings_held", "waiting",
}
SECRETS = ("Gizli Tedarikci", "TR330006100519786457841326", "987654321", "gizli-ekstre.csv", "gizli aciklama")


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest.fixture(autouse=True)
def no_mail_sender(monkeypatch):
    """No sender configured: nothing leaves, and the inviting owner gets the link to pass on."""
    monkeypatch.setattr(mail_capability, "delivery", lambda: "not_configured")


async def owner_of(client, email: str, name: str) -> tuple[dict[str, str], str, str]:
    headers, org_id, user_id = await kullanici(client, email, role="owner")
    async with client._maker() as db:
        org = await db.get(Organization, org_id)
        org.name, org.regional_packs = name, ["tr"]
        await db.commit()
    return headers, org_id, user_id


async def invite(client, owner: dict[str, str], email: str, role: str = "viewer") -> str:
    r = await client.post(f"{P}/org/invite", headers=owner, json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    return r.json()["data"]["accept_url"].split("token=")[1]


async def invited_accountant(client, owner: dict[str, str], email: str) -> tuple[dict[str, str], str]:
    """The whole flow for someone with no account: invited as read-only, accepts, is signed in."""
    token = await invite(client, owner, email)
    r = await client.post(f"{P}/org/invite/accept", json={"token": token, "password": PAROLA, "full_name": "M"})
    assert r.status_code == 201, r.text
    data = r.json()["data"]
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["user_id"]


async def seed(client, org_id: str, user_id: str, *, held: int, day: int = 10) -> str:
    """A finished upload, one bank movement and `held` waiting rows, all carrying values that must not travel."""
    async with client._maker() as db:
        job = AnalysisJob(
            filename=SECRETS[3], file_path="/x.csv", file_type="csv", org_id=org_id, user_id=user_id,
            status=JobStatus.COMPLETED, created_at=datetime(2026, 3, day + 1, 9, tzinfo=UTC),
        )
        db.add(job)
        await db.flush()
        db.add(CanonicalTransaction(
            org_id=org_id, source_type="upload", source_record_id=f"r{day}", basis="cash",
            transaction_date=datetime(2026, 3, day, tzinfo=UTC), amount_cents=987654321, currency="TRY",
            direction="expense", counterparty=SECRETS[0], description=SECRETS[4],
        ))
        for i in range(held):
            db.add(HeldTransaction(
                job_id=job.id, org_id=org_id, row_key=f"{org_id}-{i}", status=PENDING,
                payload={"counterparty": SECRETS[0], "iban": SECRETS[1], "amount_cents": 987654321},
            ))
        await db.commit()
        return job.id


async def listed(client, headers: dict[str, str], query: str = "") -> dict[str, Any]:
    r = await client.get(WORKLOAD + query, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


# ── the invited accountant finds the company ─────────────────────────────────

async def test_an_accountant_invited_read_only_sees_the_company_on_their_work_list(client):
    owner, a, owner_id = await owner_of(client, "sahip-a@a.com", "Alfa")
    await seed(client, a, owner_id, held=3)
    musavir, _ = await invited_accountant(client, owner, "musavir@ofis.com")

    got = await listed(client, musavir)

    assert got["organizations"] == [{
        "org_id": a, "name": "Alfa", "role": "viewer", "read_only": True, "open_rows": 3,
        "last_bank_movement_on": "2026-03-10", "last_upload_on": "2026-03-11",
        "pending_onay": None, "month_to_close": None, "briefings_held": None, "waiting": 0,
    }]
    assert got["total_waiting"] == 0, "nothing on a read-only row is this person's to do"


async def test_an_accountant_with_an_office_of_their_own_sees_the_client_without_switching(client):
    owner, a, _ = await owner_of(client, "sahip-a@a.com", "Alfa")
    office, office_org, _ = await owner_of(client, "musavir@ofis.com", "Ofis")
    token = await invite(client, owner, "musavir@ofis.com")
    r = await client.post(f"{P}/org/invite/accept", json={"token": token, "password": PAROLA})
    assert r.status_code == 201, r.text

    rows = (await listed(client, office))["organizations"]

    assert {(x["org_id"], x["role"], x["read_only"]) for x in rows} == {(a, "viewer", True), (office_org, "owner", False)}


async def test_no_data_is_said_as_none_not_as_a_date_or_as_up_to_date(client):
    owner, _, _ = await owner_of(client, "sahip-a@a.com", "Alfa")
    musavir, _ = await invited_accountant(client, owner, "musavir@ofis.com")
    row = (await listed(client, musavir))["organizations"][0]
    assert row["open_rows"] == 0 and row["last_bank_movement_on"] is None and row["last_upload_on"] is None


async def test_waiting_counts_what_the_role_can_act_on(client):
    owner, a, owner_id = await owner_of(client, "sahip-a@a.com", "Alfa")
    await seed(client, a, owner_id, held=2)
    token = await invite(client, owner, "musavir@ofis.com", "smmm")
    r = await client.post(f"{P}/org/invite/accept", json={"token": token, "password": PAROLA})
    smmm = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
    async with client._maker() as db:
        period = accountant.previous_month()
        db.add(DonemKilidi(org_id=a, donem=period, kilitleyen_user_id=owner_id))
        await db.commit()

    row = (await listed(client, smmm))["organizations"][0]

    assert (row["role"], row["read_only"], row["open_rows"], row["pending_onay"], row["waiting"]) == ("smmm", False, 2, 0, 2)
    assert accountant.WRITERS == WRITER_ROLES, "the list's idea of who can answer is the guard's"


# ── read-only stays read-only ────────────────────────────────────────────────

async def test_the_read_only_accountant_cannot_answer_a_question_or_close_a_month(client):
    owner, a, owner_id = await owner_of(client, "sahip-a@a.com", "Alfa")
    job_id = await seed(client, a, owner_id, held=1)
    musavir, _ = await invited_accountant(client, owner, "musavir@ofis.com")
    async with client._maker() as db:
        row_id = (await db.execute(select(HeldTransaction.id))).scalar_one()

    writes = [
        ("/held-rows/release", {"ids": [row_id]}),
        ("/held-rows/reject", {"ids": [row_id]}),
        ("/held-rows/file-direction", {"job_id": job_id, "direction": "expense"}),
        ("/held-rows/file-currency", {"job_id": job_id, "currency": "TRY"}),
        ("/smmm/donem-kilitleri", {"donem": "2026-01"}),
    ]
    for path, body in writes:
        r = await client.post(P + path, headers=musavir, json=body)
        assert r.status_code == 403, f"{path}: {r.status_code} {r.text}"
    # nor read the rows behind the count: counterparty, IBAN and amount stay with the company
    for path in ("/held-rows", "/held-rows/file-questions", "/held-rows/currency-questions"):
        assert (await client.get(P + path, headers=musavir)).status_code == 403, path
    async with client._maker() as db:
        assert (await db.execute(select(HeldTransaction.status))).scalar_one() == PENDING


# ── tenant isolation ─────────────────────────────────────────────────────────

async def test_a_company_the_accountant_is_not_a_member_of_is_neither_listed_nor_readable(client):
    owner_a, a, _ = await owner_of(client, "sahip-a@a.com", "Alfa")
    _, b, owner_b_id = await owner_of(client, "sahip-b@b.com", "Beta Gizli")
    job_b = await seed(client, b, owner_b_id, held=7)
    musavir, _ = await invited_accountant(client, owner_a, "musavir@ofis.com")

    for query in ("", f"?org_id={b}"):  # the list takes no organisation from the caller
        got = await listed(client, musavir, query)
        assert [x["org_id"] for x in got["organizations"]] == [a]
        assert b not in str(got) and "Beta" not in str(got)

    assert (await client.post(f"{P}/org/switch", headers=musavir, json={"org_id": b})).status_code == 404
    for path in (f"/held-rows?job_id={job_b}", f"/held-rows?org_id={b}", f"/analysis/{job_b}"):
        r = await client.get(P + path, headers=musavir)
        assert r.status_code in (403, 404), f"{path}: {r.status_code} {r.text}"
    assert (await client.get(WORKLOAD)).status_code in (401, 403)


async def test_removing_the_membership_empties_the_list_at_once(client):
    owner, a, _ = await owner_of(client, "sahip-a@a.com", "Alfa")
    musavir, musavir_id = await invited_accountant(client, owner, "musavir@ofis.com")
    assert [x["org_id"] for x in (await listed(client, musavir))["organizations"]] == [a]

    assert (await client.delete(f"{P}/org/members/{musavir_id}", headers=owner)).status_code == 200

    # the same token, the very next request
    assert await listed(client, musavir) == {"organizations": [], "total_waiting": 0}


async def test_a_deactivated_company_leaves_the_list(client):
    owner, a, _ = await owner_of(client, "sahip-a@a.com", "Alfa")
    musavir, _ = await invited_accountant(client, owner, "musavir@ofis.com")
    async with client._maker() as db:
        (await db.get(Organization, a)).is_active = False
        await db.commit()
    assert (await listed(client, musavir))["organizations"] == []


async def test_two_accountants_do_not_see_each_others_clients(client):
    owner_a, a, _ = await owner_of(client, "sahip-a@a.com", "Alfa")
    owner_b, b, _ = await owner_of(client, "sahip-b@b.com", "Beta")
    bir, _ = await invited_accountant(client, owner_a, "bir@ofis.com")
    iki, _ = await invited_accountant(client, owner_b, "iki@ofis.com")

    first, second = await listed(client, bir), await listed(client, iki)

    assert [x["org_id"] for x in first["organizations"]] == [a] and b not in str(first)
    assert [x["org_id"] for x in second["organizations"]] == [b] and a not in str(second)


async def test_the_list_carries_counts_and_dates_only_and_each_company_its_own(client):
    owner_a, a, owner_a_id = await owner_of(client, "sahip-a@a.com", "Alfa")
    owner_b, b, owner_b_id = await owner_of(client, "sahip-b@b.com", "Beta")
    await seed(client, a, owner_a_id, held=2, day=3)
    await seed(client, b, owner_b_id, held=5, day=20)
    musavir, _ = await invited_accountant(client, owner_a, "musavir@ofis.com")
    token = await invite(client, owner_b, "musavir@ofis.com")
    assert (await client.post(f"{P}/org/invite/accept", json={"token": token, "password": PAROLA})).status_code == 201

    r = await client.get(WORKLOAD, headers=musavir)
    rows = {x["name"]: x for x in r.json()["data"]["organizations"]}

    assert {n: (x["open_rows"], x["last_bank_movement_on"]) for n, x in rows.items()} == {
        "Alfa": (2, "2026-03-03"), "Beta": (5, "2026-03-20"),
    }
    assert all(set(x) == ROW_KEYS for x in rows.values())
    assert not [s for s in SECRETS if s in r.text]
