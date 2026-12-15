"""Müşteri kartı: the card and the list are built from the records; contact details and the same-customer mark are the
owner's own, kept per organisation, and leave no score, no verdict and no outgoing message."""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest_asyncio
from sqlalchemy import select

from app.core import clock
from app.models.customer_contact import CustomerContact
from app.models.customer_link import CustomerLink
from app.models.decision import Decision
from app.models.open_item_match import OpenItemMatch
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_receivable_chase import _item, _member

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
P = "/api/v1/ledger"
CONTACT = {"email": "Ayse@Mavi.com", "phone": "0532 111 22 33", "contact_person": "Ayşe Hanım", "note": "Öğleden sonra"}


@pytest_asyncio.fixture
async def client():
    with clock.pinned(NOW):
        async with bellek_istemcisi() as c:
            yield c


async def _settle(client, org_id: str, item_id: str, paid_on: date, row: str = "r") -> None:
    async with client._maker() as db:
        from app.models.open_item import OpenItem

        item = await db.get(OpenItem, item_id)
        assert item is not None
        item.status, item.paid_cents = "settled", item.amount_cents
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id=f"{row}-{item_id}"[:36], amount_cents=item.amount_cents,
                             method="manual", status="confirmed", matched_on=paid_on))
        await db.commit()


async def _card(client, headers, key: str) -> dict:
    res = await client.get(f"{P}/customers/{key}", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["data"]


async def _two_customers(client, org_id: str) -> tuple[str, str]:
    a = await _item(client, org_id, n=1, counterparty="Mavi Tekstil A.Ş.", document_id="F-1", due_date=date(2026, 11, 12))
    b = await _item(client, org_id, n=2, counterparty="MAVI TEKSTIL SAN VE TIC AS", document_id="F-2", due_date=date(2026, 12, 1), amount_cents=5_000)
    return a, b


# ── the card ─────────────────────────────────────────────────────────────────

async def test_the_card_totals_each_currency_apart_and_shows_each_record_under_its_own_name(client):
    owner, org_id, _ = await kullanici(client, "mk-sahip@example.com")
    a = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1", due_date=date(2026, 11, 12), amount_cents=120_000)
    await _item(client, org_id, n=2, counterparty="MAVİ AS", document_id="F-2", due_date=None, currency="USD", amount_cents=5_000)
    await _item(client, org_id, n=3, counterparty="Mavi AŞ", document_id="F-3", due_date=date(2027, 1, 5), currency="TRY", amount_cents=10_000, paid_cents=4_000)
    await _item(client, org_id, n=4, counterparty="Kırmızı AŞ", document_id="F-9")

    card = await _card(client, owner, a)
    assert card["name"] == "Mavi AŞ" and card["can_edit"] is True and card["today"] == "2026-12-15"
    rows = {r["document_no"]: r for r in card["open"]["rows"]}
    assert set(rows) == {"F-1", "F-2", "F-3"}
    assert rows["F-1"]["days_overdue"] == 33 and rows["F-3"]["days_remaining"] == 21 and rows["F-2"]["due_date"] is None
    assert rows["F-2"]["counterparty"] == "MAVİ AS"                       # the name that record was written under
    assert rows["F-3"]["remaining_cents"] == 6_000                         # part paid: what is still open
    totals = {t["currency"]: (t["count"], t["amount_cents"]) for t in card["open"]["totals"]}
    assert totals == {"TRY": (2, 126_000), "USD": (1, 5_000)}              # never one sum across currencies
    assert card["behaviour"]["enough"] is False and card["behaviour"]["closed_in_period"] == 0
    assert (await client.get(f"{P}/customers/{a}", headers=owner)).json()["data"]["key"] == (await _card(client, owner, card["key"]))["key"]


async def test_collected_items_and_measured_behaviour_use_the_last_confirmed_bank_day(client):
    owner, org_id, _ = await kullanici(client, "mk-davranis@example.com")
    ids = []
    for n, (due, paid) in enumerate([(date(2026, 9, 10), date(2026, 9, 10)), (date(2026, 9, 20), date(2026, 9, 29)), (date(2026, 10, 1), date(2026, 10, 21))], 1):
        item = await _item(client, org_id, n=n, counterparty="Mavi AŞ", document_id=f"K-{n}", due_date=due, amount_cents=10_000)
        await _settle(client, org_id, item, paid)
        ids.append(item)
    old = await _item(client, org_id, n=9, counterparty="Mavi AŞ", document_id="K-OLD", due_date=date(2025, 5, 1))
    await _settle(client, org_id, old, date(2025, 5, 20))
    card = await _card(client, owner, ids[0])
    b = card["behaviour"]
    assert (b["enough"], b["closed_in_period"], b["on_time"], b["late"], b["median_delay_days"], b["longest_delay_days"]) == (True, 3, 1, 2, 14.5, 20)
    assert [r["document_no"] for r in card["collected"]["rows"]][:1] == ["K-3"]            # newest payment first
    assert all(r["paid_on"] >= "2025-12-15" for r in card["collected"]["rows"])            # collected: last 12 months only
    assert {r["document_no"]: r["delay_days"] for r in card["collected"]["rows"]} == {"K-1": 0, "K-2": 9, "K-3": 20}
    assert not any(k in str(card).lower() for k in ("score", "rating", "risk", "kötü"))


async def test_too_few_closed_records_say_so_and_give_no_figures(client):
    owner, org_id, _ = await kullanici(client, "mk-az@example.com")
    for n in (1, 2):
        item = await _item(client, org_id, n=n, counterparty="Mavi AŞ", document_id=f"A-{n}", due_date=date(2026, 9, 1))
        await _settle(client, org_id, item, date(2026, 9, 9))
    open_one = await _item(client, org_id, n=3, counterparty="Mavi AŞ", document_id="A-3", due_date=date(2026, 12, 1))
    b = (await _card(client, owner, open_one))["behaviour"]
    assert (b["enough"], b["measured"], b["min_closed"]) == (False, 2, 3)
    assert (b["on_time"], b["late"], b["median_delay_days"], b["longest_delay_days"]) == (None, None, None, None)


async def test_promises_reminders_and_decisions_appear_on_the_card(client):
    owner, org_id, _ = await kullanici(client, "mk-gecmis@example.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1", due_date=date(2026, 11, 12))
    assert (await client.put(f"{P}/open-items/{item}/chase", headers=owner, json={"note": "aradım"})).status_code == 200
    url = f"{P}/open-items/{item}/reminder-draft/prepared"
    assert (await client.post(url, headers=owner, json={"tone": "nazik", "action": "copied"})).status_code == 200
    card = await _card(client, owner, item)
    assert [r["tone"] for r in card["reminders"]] == ["nazik"] and card["reminders"][0]["action"] == "copied"
    assert card["decisions"] and {d["kind"] for d in card["decisions"]} <= {"owner_statement"}
    assert card["promises"]["given"] == 0 and card["promises"]["chased_without_promise"] == 1


# ── list ─────────────────────────────────────────────────────────────────────

async def test_the_list_has_one_line_per_customer_with_facts_only(client):
    owner, org_id, _ = await kullanici(client, "mk-liste@example.com")
    a = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1", due_date=date(2026, 11, 12))
    await _item(client, org_id, n=2, counterparty="Mavi AŞ", document_id="F-2", due_date=date(2026, 12, 1), currency="USD", amount_cents=5_000)
    await _item(client, org_id, n=3, counterparty="Kırmızı AŞ", document_id="F-3", due_date=date(2027, 1, 1))
    await _item(client, org_id, n=4, counterparty="Tedarikçi AŞ", direction="payable", document_id="P-1")
    assert (await client.post(f"{P}/open-items/{a}/reminder-draft/prepared", headers=owner, json={"tone": "nazik", "action": "copied"})).status_code == 200
    data = (await client.get(f"{P}/customers", headers=owner)).json()["data"]
    assert data["truncated"] is False
    names = [c["name"] for c in data["customers"]]
    assert names == ["Kırmızı AŞ", "Mavi AŞ"]                                  # payables are not customers
    mavi = data["customers"][1]
    assert mavi["open_count"] == 2 and mavi["oldest_overdue_days"] == 33 and mavi["last_reminder_prepared"] == "2026-12-15"
    assert {t["currency"]: t["amount_cents"] for t in mavi["open_totals"]} == {"TRY": 100_000_00, "USD": 5_000}
    assert data["customers"][0]["oldest_overdue_days"] is None and data["customers"][0]["last_reminder_prepared"] is None
    assert not {"score", "rating", "risk", "rank"} & set(mavi)


# ── contact ──────────────────────────────────────────────────────────────────

async def test_contact_details_are_validated_stored_shown_back_and_deletable(client):
    owner, org_id, _ = await kullanici(client, "mk-iletisim@example.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1", due_date=date(2026, 11, 12))
    url = f"{P}/customers/{item}/contact"
    assert (await _card(client, owner, item))["contact"]["held"] is False

    bad = await client.put(url, headers=owner, json={"email": "yanlis"})
    assert bad.status_code == 422 and bad.json()["details"]["code"] == "email_invalid" and "ad@alanadi.com" in bad.json()["error"]
    bad = await client.put(url, headers=owner, json={"phone": "12345"})
    assert bad.status_code == 422 and bad.json()["details"]["code"] == "phone_country"

    ok = await client.put(url, headers=owner, json=CONTACT)
    assert ok.status_code == 200
    view = ok.json()["data"]
    assert (view["held"], view["email"], view["phone"], view["phone_display"], view["contact_person"]) == (True, "ayse@mavi.com", "905321112233", "+90 532 111 22 33", "Ayşe Hanım")
    assert view["updated_at"] and view["updated_by"] is not None
    assert (await _card(client, owner, item))["contact"]["email"] == "ayse@mavi.com"

    # No contact value is copied into the append-only decision record.
    async with client._maker() as db:
        assert not any("ayse@mavi.com" in str(d.after) + str(d.before) + str(d.evidence_refs) for d in (await db.execute(select(Decision))).scalars())

    assert (await client.put(url, headers=owner, json={})).json()["data"]["held"] is False   # all empty deletes
    assert (await client.put(url, headers=owner, json=CONTACT)).status_code == 200
    assert (await client.delete(url, headers=owner)).json()["data"]["removed"] >= 1
    assert (await _card(client, owner, item))["contact"]["held"] is False


async def test_the_reminder_draft_takes_its_recipient_from_the_card(client):
    owner, org_id, _ = await kullanici(client, "mk-taslak@example.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1", due_date=date(2026, 11, 12))
    draft = f"{P}/open-items/{item}/reminder-draft"
    before = (await client.get(draft, headers=owner)).json()["data"]
    assert before["contact"]["from_card"] is False and "contact_not_held" in {u["code"] for u in before["unknowns"]}
    assert (await client.put(f"{P}/customers/{item}/contact", headers=owner, json={"email": "a@mavi.com"})).status_code == 200
    after = (await client.get(draft, headers=owner)).json()["data"]
    assert (after["contact"]["email"], after["contact"]["phone"], after["contact"]["from_card"]) == ("a@mavi.com", None, True)
    codes = {u["code"] for u in after["unknowns"]}
    assert "contact_not_held" not in codes and "contact_phone_not_held" in codes and "contact_email_not_held" not in codes


# ── similar names and the same-customer mark ─────────────────────────────────

async def test_similar_spellings_are_offered_never_merged_and_the_mark_is_a_reversible_decision(client):
    owner, org_id, _ = await kullanici(client, "mk-benzer@example.com")
    a, b = await _two_customers(client, org_id)
    card_a, card_b = await _card(client, owner, a), await _card(client, owner, b)
    assert [s["name"] for s in card_a["similar"]] == ["MAVI TEKSTIL SAN VE TIC AS"] and card_a["similar"][0]["key"] == card_b["key"]
    assert [r["document_no"] for r in card_a["open"]["rows"]] == ["F-1"]      # not merged by itself

    mark = f"{P}/customers/{a}/same-as"
    assert (await client.post(mark, headers=owner, json={"other_key": card_b["key"]})).status_code == 422   # no confirmation: refused
    done = await client.post(mark, headers=owner, json={"other_key": card_b["key"], "confirm": True})
    assert done.status_code == 200
    link_id = done.json()["data"]["id"]
    merged = await _card(client, owner, a)
    assert sorted(r["document_no"] for r in merged["open"]["rows"]) == ["F-1", "F-2"]
    assert {r["counterparty"] for r in merged["open"]["rows"]} == {"Mavi Tekstil A.Ş.", "MAVI TEKSTIL SAN VE TIC AS"}   # original names kept
    assert merged["similar"] == [] and [lk["id"] for lk in merged["links"]] == [link_id]
    assert (await _card(client, owner, b))["key"] == merged["key"]            # one customer, either name opens it
    again = await client.post(mark, headers=owner, json={"other_key": card_b["key"], "confirm": True})
    assert again.status_code == 409
    assert len((await client.get(f"{P}/customers", headers=owner)).json()["data"]["customers"]) == 1

    assert (await client.delete(f"{P}/customers/links/{link_id}", headers=owner)).status_code == 200
    assert (await client.delete(f"{P}/customers/links/{link_id}", headers=owner)).status_code == 409
    assert len((await client.get(f"{P}/customers", headers=owner)).json()["data"]["customers"]) == 2
    assert [r["document_no"] for r in (await _card(client, owner, a))["open"]["rows"]] == ["F-1"]
    async with client._maker() as db:
        kinds = [(d.kind, d.outcome) for d in (await db.execute(select(Decision).where(Decision.kind == "customer_link").order_by(Decision.decided_at))).scalars()]
        row = (await db.execute(select(CustomerLink))).scalar_one()
    assert kinds == [("customer_link", "linked"), ("customer_link", "unlinked")] and row.revoked_at is not None   # the history stays


async def test_a_customer_cannot_be_marked_the_same_as_itself_or_a_stranger(client):
    owner, org_id, _ = await kullanici(client, "mk-kendi@example.com")
    a = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1")
    key = (await _card(client, owner, a))["key"]
    assert (await client.post(f"{P}/customers/{a}/same-as", headers=owner, json={"other_key": key, "confirm": True})).status_code == 409
    assert (await client.post(f"{P}/customers/{a}/same-as", headers=owner, json={"other_key": "n000000000000", "confirm": True})).status_code == 404
    assert (await client.post(f"{P}/customers/{a}/same-as", headers=owner, json={"other_key": "baska", "confirm": True})).status_code == 404


async def test_the_contact_follows_a_merged_customer(client):
    owner, org_id, _ = await kullanici(client, "mk-birlesik@example.com")
    a, b = await _two_customers(client, org_id)
    key_b = (await _card(client, owner, b))["key"]
    assert (await client.put(f"{P}/customers/{b}/contact", headers=owner, json={"email": "b@mavi.com"})).status_code == 200
    assert (await client.post(f"{P}/customers/{a}/same-as", headers=owner, json={"other_key": key_b, "confirm": True})).status_code == 200
    assert (await _card(client, owner, a))["contact"]["email"] == "b@mavi.com"
    draft = (await client.get(f"{P}/open-items/{a}/reminder-draft", headers=owner)).json()["data"]
    assert draft["contact"]["email"] == "b@mavi.com" and draft["contact"]["from_card"] is True


async def test_the_reminder_list_and_draft_follow_the_same_customer_mark(client):
    owner, org_id, _ = await kullanici(client, "mk-hatirlatma@example.com")
    a, b = await _two_customers(client, org_id)
    listing = f"{P}/reminder-drafts/customers"
    assert len((await client.get(listing, headers=owner)).json()["data"]) == 2
    assert (await client.post(f"{P}/open-items/{b}/reminder-draft/prepared", headers=owner, json={"tone": "nazik", "action": "copied"})).status_code == 200
    key_b = (await _card(client, owner, b))["key"]
    assert (await client.post(f"{P}/customers/{a}/same-as", headers=owner, json={"other_key": key_b, "confirm": True})).status_code == 200
    rows = (await client.get(listing, headers=owner)).json()["data"]
    assert len(rows) == 1 and rows[0]["item_count"] == 2 and rows[0]["last_prepared"]["on"] == "2026-12-15"
    for item in (a, b):
        draft = (await client.get(f"{P}/open-items/{item}/reminder-draft", headers=owner)).json()["data"]
        assert draft["item_count"] == 2 and len(draft["history"]) == 1
    assert [r["tone"] for r in (await _card(client, owner, a))["reminders"]] == ["nazik"]
    link = (await _card(client, owner, a))["links"][0]["id"]
    assert (await client.delete(f"{P}/customers/links/{link}", headers=owner)).status_code == 200
    assert len((await client.get(listing, headers=owner)).json()["data"]) == 2


# ── tenants and roles ────────────────────────────────────────────────────────

async def test_another_company_gets_the_same_404_for_every_route_and_sees_nothing(client):
    owner, org_id, _ = await kullanici(client, "mk-a@example.com")
    other, other_org, _ = await kullanici(client, "mk-b@example.com")
    a, b = await _two_customers(client, org_id)
    token = (await _card(client, owner, a))["key"]
    link = (await client.post(f"{P}/customers/{a}/same-as", headers=owner, json={"other_key": (await _card(client, owner, b))["key"], "confirm": True})).json()["data"]["id"]
    for key in (a, token, "nope", "n000000000000"):
        assert (await client.get(f"{P}/customers/{key}", headers=other)).status_code == 404, key
        assert (await client.put(f"{P}/customers/{key}/contact", headers=other, json=CONTACT)).status_code == 404, key
        assert (await client.delete(f"{P}/customers/{key}/contact", headers=other)).status_code == 404, key
        assert (await client.post(f"{P}/customers/{key}/same-as", headers=other, json={"other_key": token, "confirm": True})).status_code == 404, key
    assert (await client.delete(f"{P}/customers/links/{link}", headers=other)).status_code == 404
    assert (await client.delete(f"{P}/customers/links/nope", headers=other)).status_code == 404
    assert (await client.get(f"{P}/customers", headers=other)).json()["data"]["customers"] == []
    # Their own same-named customer is a different customer: no shared contact, no shared link.
    mine = await _item(client, other_org, n=1, counterparty="Mavi Tekstil A.Ş.", document_id="F-1")
    assert (await _card(client, other, mine))["contact"]["held"] is False and (await _card(client, other, mine))["links"] == []
    assert (await client.put(f"{P}/customers/{a}/contact", headers=owner, json=CONTACT)).status_code == 200
    assert (await _card(client, other, mine))["contact"]["held"] is False


async def test_who_may_read_and_who_may_edit(client):
    owner, org_id, _ = await kullanici(client, "mk-rol@example.com")
    a, b = await _two_customers(client, org_id)
    key_b = (await _card(client, owner, b))["key"]
    for role, edits in (("cfo", True), ("admin", True), ("smmm", False)):
        heads = await _member(client, f"mk-{role}@example.com", org_id, role)
        assert (await client.get(f"{P}/customers", headers=heads)).status_code == 200, role
        card = await client.get(f"{P}/customers/{a}", headers=heads)
        assert card.status_code == 200 and card.json()["data"]["can_edit"] is edits, role
        assert (await client.put(f"{P}/customers/{a}/contact", headers=heads, json={"email": f"{role}@mavi.com"})).status_code == (200 if edits else 403), role
        assert (await client.post(f"{P}/customers/{a}/same-as", headers=heads, json={"other_key": key_b, "confirm": True})).status_code in ((200, 409) if edits else (403,)), role
    for role in ("analyst", "viewer"):
        heads = await _member(client, f"mk-{role}@example.com", org_id, role)
        for method, path, body in (("get", "customers", None), ("get", f"customers/{a}", None), ("put", f"customers/{a}/contact", CONTACT), ("delete", f"customers/{a}/contact", None)):
            res = await getattr(client, method)(f"{P}/{path}", headers=heads, **({"json": body} if body else {}))
            assert res.status_code == 403, (role, method, path)


# ── erasure ──────────────────────────────────────────────────────────────────

async def test_the_contacts_and_links_are_in_the_export_and_the_erasure_paths(client):
    from app.services.org_erasure import derive_scope
    from app.services.privacy.registry_tables import TABLES

    scope = derive_scope()
    assert "customer_contacts" in scope and "customer_links" in scope        # erased with the company, derived from org_id
    assert {"customer_contacts", "customer_links"} <= set(TABLES)
    owner, org_id, _ = await kullanici(client, "mk-silme@example.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1")
    assert (await client.put(f"{P}/customers/{item}/contact", headers=owner, json=CONTACT)).status_code == 200
    async with client._maker() as db:
        row = (await db.execute(select(CustomerContact))).scalar_one()
        assert row.org_id == org_id and row.email == "ayse@mavi.com"
