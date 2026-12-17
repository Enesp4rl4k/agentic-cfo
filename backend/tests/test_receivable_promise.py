"""The customer's promised day on a chase mark, the line of statements, the bank match after it, and each
customer's payment-delay history (from confirmed matches only; history, never a forecast)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest_asyncio
from sqlalchemy import select

from app.core.clock import business_today
from app.models.decision import Decision
from app.models.open_item import OpenItem
from app.models.open_item_match import OpenItemMatch
from app.services.cash_radar import compute_cash_radar
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_receivable_chase import ANCHOR, CHASES, _chase, _item, _member


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _match(client, org_id: str, item_id: str, day: date, status: str = "confirmed", n: int = 1) -> None:
    async with client._maker() as db:
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id=f"row-{item_id}-{n}", amount_cents=1000,
                             method="test", status=status, matched_on=day))
        await db.commit()


async def _marks(client, headers) -> list[dict]:
    return (await client.get(CHASES, headers=headers)).json()["data"]["marks"]


async def test_a_promise_is_stored_in_the_statement_and_a_new_one_supersedes_it(client):
    owner, org_id, _ = await kullanici(client, "soz-sahip@example.com")
    item = await _item(client, org_id)
    first = business_today() + timedelta(days=5)
    second = business_today() + timedelta(days=9)

    put = await client.put(_chase(item), headers=owner, json={"note": "muhasebe dedi", "promised_on": first.isoformat()})
    assert put.status_code == 200
    assert put.json()["data"]["promised_on"] == first.isoformat() and put.json()["data"]["matched_on"] is None
    assert (await client.put(_chase(item), headers=owner, json={"promised_on": second.isoformat()})).status_code == 200

    marks = await _marks(client, owner)
    assert len(marks) == 1 and marks[0]["promised_on"] == second.isoformat()
    # history: both statements, oldest first, each with its own promise; the note of the first is kept
    assert [(h["kind"], h["promised_on"], h["note"]) for h in marks[0]["history"]] == [
        ("chased", first.isoformat(), "muhasebe dedi"), ("chased", second.isoformat(), None)]

    async with client._maker() as db:   # append-only: two rows, the second supersedes the first; no new column used
        rows = (await db.execute(select(Decision).where(Decision.target_id == item).order_by(Decision.decided_at))).scalars().all()
    assert len(rows) == 2 and rows[1].supersedes_id == rows[0].id
    assert rows[0].after == {"verification": "owner_stated", "promised_on": first.isoformat()}

    # a bare mark still works (older clients) and carries no promise
    assert (await client.put(_chase(item), headers=owner, json={})).status_code == 200
    assert (await _marks(client, owner))[0]["promised_on"] is None
    # taking the mark back hides the line from the list; marking again brings the whole line back
    assert (await client.delete(_chase(item), headers=owner)).status_code == 200
    assert await _marks(client, owner) == []
    assert (await client.put(_chase(item), headers=owner, json={})).status_code == 200
    assert [h["kind"] for h in (await _marks(client, owner))[0]["history"]] == [
        "chased", "chased", "chased", "chase_withdrawn", "chased"]


async def test_a_promise_far_off_is_refused_and_leaves_nothing(client):
    owner, org_id, _ = await kullanici(client, "soz-aralik@example.com")
    item = await _item(client, org_id)
    for day in (business_today() - timedelta(days=60), business_today() + timedelta(days=800)):
        assert (await client.put(_chase(item), headers=owner, json={"promised_on": day.isoformat()})).status_code == 409
    assert (await client.put(_chase(item), headers=owner, json={"promised_on": "not-a-date"})).status_code == 422
    async with client._maker() as db:
        assert (await db.execute(select(Decision).where(Decision.target_id == item))).first() is None


async def test_the_match_after_the_statement_is_shown_only_when_confirmed(client):
    owner, org_id, _ = await kullanici(client, "soz-eslesme@example.com")
    item = await _item(client, org_id)
    await client.put(_chase(item), headers=owner, json={"promised_on": business_today().isoformat()})
    await _match(client, org_id, item, business_today() + timedelta(days=2), status="proposed")
    await _match(client, org_id, item, business_today() + timedelta(days=3), status="rejected", n=2)
    assert (await _marks(client, owner))[0]["matched_on"] is None   # proposed and rejected are no payment
    await _match(client, org_id, item, business_today() - timedelta(days=30), n=3)   # before the call: not "after"
    assert (await _marks(client, owner))[0]["matched_on"] is None
    await _match(client, org_id, item, business_today() + timedelta(days=1), n=4)
    assert (await _marks(client, owner))[0]["matched_on"] == (business_today() + timedelta(days=1)).isoformat()


async def test_roles_and_other_organisations(client):
    owner, org_id, _ = await kullanici(client, "soz-rol@example.com")
    other, _, _ = await kullanici(client, "soz-baska@example.com")
    item = await _item(client, org_id)
    body = {"note": "gizli", "promised_on": (business_today() + timedelta(days=3)).isoformat()}
    await client.put(_chase(item), headers=owner, json=body)
    viewer = await _member(client, "soz-viewer@example.com", org_id, "viewer")
    seen = (await client.get(CHASES, headers=viewer)).json()["data"]
    assert seen == {"can_mark": False, "marks": [], "customer_delays": []}
    assert (await client.put(_chase(item), headers=viewer, json=body)).status_code == 403
    assert (await client.put(_chase(item), headers=other, json=body)).status_code == 404
    assert (await _marks(client, other)) == []


async def test_the_promise_changes_no_radar_number(client):
    owner, org_id, _ = await kullanici(client, "soz-radar@example.com")
    item = await _item(client, org_id)
    # A proposed bank match is itself shown on the radar ("Bankada eşleşen ödeme var, onaylayın"), so it is made
    # before the baseline: this test is about the promise alone.
    await _match(client, org_id, item, business_today() + timedelta(days=1), status="proposed")
    async with client._maker() as db:
        before = (await compute_cash_radar(db, org_id, anchor_date=ANCHOR)).to_dict()
    body = {"note": "söz verdi", "promised_on": (business_today() + timedelta(days=4)).isoformat()}
    assert (await client.put(_chase(item), headers=owner, json=body)).status_code == 200
    async with client._maker() as db:
        after = (await compute_cash_radar(db, org_id, anchor_date=ANCHOR)).to_dict()
        # Every figure and date is as before; the only difference is the line that says promises are not counted.
        said = [x for x in after.pop("not_included") if x not in before["not_included"]]
        assert len(said) == 1 and said[0].startswith("Söz verilen tahsilat tarihleri nakit öngörüsüne katılmadı")
        assert after == {k: v for k, v in before.items() if k != "not_included"}
        row = await db.get(OpenItem, item)
        assert (row.paid_cents, row.status, row.due_date) == (0, "open", date(2024, 12, 1))


async def _closed(client, org_id: str, name: str, due: date, paid: date, n: int, currency: str = "TRY",
                  status: str = "confirmed") -> None:
    item = await _item(client, org_id, n=n, counterparty=name, due_date=due, status="settled", currency=currency)
    await _match(client, org_id, item, paid, status=status)


async def test_delay_history_is_from_confirmed_matches_and_needs_three(client):
    owner, org_id, _ = await kullanici(client, "gecikme-sahip@example.com")
    due = date(2024, 6, 1)
    # three closed: 10, 30 and -4 days after the due day (one paid early)
    await _closed(client, org_id, "Yavas AS", due, due + timedelta(days=10), 1)
    await _closed(client, org_id, "Yavas AS", due, due + timedelta(days=30), 2, currency="USD")   # days only: currency-agnostic
    await _closed(client, org_id, "Yavas AS", due, due - timedelta(days=4), 3)
    # a proposed match closes nothing for the history; only two confirmed remain for this one
    await _closed(client, org_id, "Az AS", due, due + timedelta(days=5), 4)
    await _closed(client, org_id, "Az AS", due, due + timedelta(days=6), 5)
    await _closed(client, org_id, "Az AS", due, due + timedelta(days=7), 6, status="proposed")
    # an undated closed invoice and a payable do not count
    undated = await _item(client, org_id, n=7, counterparty="Az AS", due_date=None, status="settled")
    await _match(client, org_id, undated, due + timedelta(days=9))
    payable = await _item(client, org_id, n=8, counterparty="Az AS", direction="payable", due_date=due, status="settled")
    await _match(client, org_id, payable, due + timedelta(days=9))
    # a different spelling is a different key: no fuzzy matching
    await _closed(client, org_id, "YAVAS A.S.", due, due + timedelta(days=1), 9)

    delays = (await client.get(CHASES, headers=owner)).json()["data"]["customer_delays"]
    assert delays == [{"counterparty": "Yavas AS", "closed_count": 3, "average_delay_days": 12,
                       "earliest_delay_days": -4, "latest_delay_days": 30}]


async def test_delay_history_uses_the_last_confirmed_match_of_a_part_paid_item_and_the_ten_latest(client):
    owner, org_id, _ = await kullanici(client, "gecikme-parca@example.com")
    due = date(2024, 1, 1)
    parted = await _item(client, org_id, n=1, counterparty="Parca AS", due_date=due, status="settled")
    await _match(client, org_id, parted, due + timedelta(days=2), n=1)
    await _match(client, org_id, parted, due + timedelta(days=8), n=2)   # the item was closed on its last match: 8
    await _closed(client, org_id, "Parca AS", due, due + timedelta(days=8), 2)
    await _closed(client, org_id, "Parca AS", due, due + timedelta(days=8), 3)
    for i in range(10):   # ten later ones at 100 days: the older three fall out of the window
        await _closed(client, org_id, "Parca AS", date(2024, 3, 1), date(2024, 3, 1) + timedelta(days=100) + timedelta(days=i), 10 + i)
    row = (await client.get(CHASES, headers=owner)).json()["data"]["customer_delays"][0]
    assert row["closed_count"] == 10 and row["earliest_delay_days"] == 100 and row["latest_delay_days"] == 109

    # a second organisation sees none of this
    other, _, _ = await kullanici(client, "gecikme-baska@example.com")
    assert (await client.get(CHASES, headers=other)).json()["data"]["customer_delays"] == []
