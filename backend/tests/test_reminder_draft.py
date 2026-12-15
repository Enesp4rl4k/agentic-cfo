"""Tahsilat hatırlatması taslağı: the text is built from the records alone, in three polite tones.

Nothing here sends anything or asks a model. The text names no threat, no legal step and no interest; money is
totalled per currency; a promised day is said back to the customer, and a promise still ahead is not a reason to
remind. The routes are writers-only and tenant scoped.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core import clock
from app.models.decision import Decision
from app.services.reminder_customers import document_number
from app.services.reminder_draft import (
    MAX_LISTED,
    ReminderItem,
    build_text,
    full_table,
    promise_of,
    totals,
)
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_receivable_chase import _item, _member

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
P = "/api/v1"
FORBIDDEN_WORDS = ("icra", "hukuk", "dava", "faiz", "cezai", "ihtar", "noter", "yasal", "tahsilat işlemi başlat")


def _row(n: int = 1, *, no: str | None = "FTR-1", due: date = date(2026, 11, 12), cents: int = 120_000, cur: str = "TRY") -> ReminderItem:
    return ReminderItem(id=f"i{n}", document_no=no, issue_date=date(2026, 10, 1), due_date=due, amount_cents=cents,
                        paid_cents=0, currency=cur, description=None, payment_note=None)


def _text(tone: str, items: list[ReminderItem], promise_days: list[date] | None = None) -> dict:
    return build_text(company="Örnek Ltd.", customer="Mavi AŞ", items=items, tone=tone,
                      promise=promise_of(promise_days or [], TODAY), today=TODAY)


@pytest.mark.parametrize("tone", ["nazik", "ikinci", "son"])
def test_every_tone_greets_lists_totals_asks_for_a_date_and_signs_with_the_company(tone):
    text = _text(tone, [_row(1), _row(2, no=None, due=date(2026, 12, 1), cents=50_000)])
    body = text["body"]
    assert body.startswith("Sayın Mavi AŞ Yetkilisi,")
    assert "Fatura no FTR-1, vade 12 Kasım 2026, 33 gün gecikmiş, ₺1.200,00" in body
    assert "- vade 1 Aralık 2026, 14 gün gecikmiş, ₺500,00" in body   # no number on the record: none is written
    assert "Toplam (2 kalem): ₺1.700,00" in body
    assert "hangi tarihte" in body or "net bir tarih" in body
    assert body.endswith("Saygılarımızla,\nÖrnek Ltd.")
    assert not any(w in body.lower() for w in FORBIDDEN_WORDS)
    assert "2026-" not in body and "kayıtta yok" not in body


def test_the_three_tones_differ_and_only_the_later_ones_refer_back():
    nazik, ikinci, son = (_text(t, [_row()])["body"] for t in ("nazik", "ikinci", "son"))
    assert len({nazik, ikinci, son}) == 3
    assert "daha önce" not in nazik and "daha önce" in ikinci and "son hatırlatma" in son


def test_amounts_are_totalled_per_currency_and_never_added_across():
    items = [_row(1, cents=100_000), _row(2, cents=200_000), _row(3, cents=5_000, cur="USD")]
    assert totals(items) == [{"currency": "TRY", "count": 2, "amount_cents": 300_000},
                             {"currency": "USD", "count": 1, "amount_cents": 5_000}]
    body = _text("nazik", items)["body"]
    assert "Para birimine göre toplamlar (birbirine eklenmemiştir):" in body
    assert "- ₺3.000,00 (2 kalem)" in body and "- 50,00 USD (1 kalem)" in body
    assert "₺3.050,00" not in body


def test_a_long_list_is_capped_in_the_message_and_whole_in_the_table():
    items = [_row(n, no=f"F-{n}", due=date(2026, 11, 1), cents=1_000) for n in range(1, MAX_LISTED + 6)]
    text = _text("nazik", items)
    assert text["listed"] == MAX_LISTED and text["hidden"] == 5
    assert text["body"].count("\n- Fatura no") + text["body"].count("\n- vade") == MAX_LISTED + 0
    assert "- ve 5 kalem daha" in text["body"]
    assert f"Toplam ({MAX_LISTED + 5} kalem): ₺150,00" in text["body"]   # the total covers every item, not the listed ones
    table = full_table(items, TODAY).splitlines()
    assert table[0] == "Fatura no\tVade tarihi\tGecikme (gün)\tTutar" and len(table) == 1 + MAX_LISTED + 5


def test_a_missing_document_number_is_a_dash_in_the_table_not_a_guess():
    assert full_table([_row(no=None)], TODAY).splitlines()[1].startswith("—\t12 Kasım 2026\t33\t")


def test_a_passed_promise_is_said_back_and_a_reminder_is_suggested():
    promise = promise_of([date(2026, 12, 10)], TODAY)
    assert (promise.state, promise.suggested) == ("passed", True)
    body = _text("nazik", [_row()], [date(2026, 12, 10)])["body"]
    assert "10 Aralık 2026 tarihinde ödeme yapılacağını belirtmiştiniz; ancak bu tarih geçti" in body


def test_a_promise_still_ahead_is_not_a_reason_to_remind():
    for day in (TODAY, date(2026, 12, 20)):
        promise = promise_of([day], TODAY)
        assert (promise.state, promise.suggested) == ("upcoming", False)
    assert "bir kez daha teyit etmek isteriz" in _text("nazik", [_row()], [date(2026, 12, 20)])["body"]


def test_several_different_promised_days_name_none_of_them_in_the_text():
    promise = promise_of([date(2026, 12, 10), date(2026, 12, 20)], TODAY)
    assert (promise.state, promise.suggested, promise.single) == ("several", False, None)
    assert "belirtmiştiniz" not in _text("nazik", [_row()], [date(2026, 12, 10), date(2026, 12, 20)])["body"]


def test_no_promise_means_a_reminder_is_suggested():
    assert (promise_of([], TODAY).state, promise_of([], TODAY).suggested) == ("none", True)


def test_a_document_number_is_what_a_person_would_recognise():
    assert document_number("ABC2026000000123") == "ABC2026000000123"
    assert document_number("123e4567-e89b-12d3-a456-426614174000") is None   # an ETTN is not a number
    assert document_number("inv:s:n0123456789ab:2026/45") == "2026/45"
    assert document_number("2026/45") == "2026/45" and document_number("  ") is None


# ── routes ───────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    with clock.pinned(NOW):
        async with bellek_istemcisi() as c:
            yield c


def _draft(item: str, tone: str = "nazik") -> str:
    return f"{P}/ledger/open-items/{item}/reminder-draft?tone={tone}"


async def test_the_draft_for_a_customer_lists_its_overdue_items_and_what_is_unknown(client):
    owner, org_id, _ = await kullanici(client, "hat-sahip@example.com")
    a = await _item(client, org_id, n=1, counterparty="Mavi AŞ", document_id="F-1", due_date=date(2026, 11, 12))
    await _item(client, org_id, n=2, counterparty="Mavi AŞ", document_id="123e4567-e89b-12d3-a456-426614174000",
                due_date=date(2026, 12, 1), currency="USD", amount_cents=5_000)
    await _item(client, org_id, n=3, counterparty="Mavi AŞ", document_id="F-3", due_date=None)
    await _item(client, org_id, n=4, counterparty="Mavi AŞ", document_id="F-4", due_date=date(2027, 1, 5))   # not due yet
    await _item(client, org_id, n=5, counterparty="Kırmızı AŞ", document_id="F-5", due_date=date(2026, 11, 1))

    data = (await client.get(_draft(a), headers=owner)).json()["data"]
    assert data["customer"] == "Mavi AŞ" and data["item_count"] == 2
    assert [b["days_overdue"] for b in data["basis"]] == [33, 14] and [b["document_no"] for b in data["basis"]] == ["F-1", None]
    assert [t["currency"] for t in data["totals"]] == ["TRY", "USD"]
    assert data["contact"] == {"email": None, "phone": None, "phone_display": None, "contact_person": None, "from_card": False}
    assert "token" not in data
    assert {u["code"]: u["count"] for u in data["unknowns"]} == {
        "document_no_missing": 1, "no_due_date": 1, "contact_not_held": 1, "dispute_not_tracked": 1}
    assert data["promise"] == {"state": "none", "dates": [], "suggested": True}
    assert data["body"].startswith("Sayın Mavi AŞ Yetkilisi,") and data["history"] == []

    # The second and last tones with no earlier reminder on record say so: the owner may not have written before.
    second = (await client.get(_draft(a, "ikinci"), headers=owner)).json()["data"]
    assert "earlier_reminder_not_recorded" in {u["code"] for u in second["unknowns"]}
    assert (await client.get(_draft(a, "sert"), headers=owner)).status_code == 422


async def test_a_promise_the_owner_wrote_down_shows_in_the_draft_and_in_the_customer_list(client):
    owner, org_id, _ = await kullanici(client, "hat-soz@example.com")
    ahead = await _item(client, org_id, n=1, counterparty="Mavi AŞ", due_date=date(2026, 11, 12))
    gone = await _item(client, org_id, n=2, counterparty="Sarı AŞ", due_date=date(2026, 11, 12))
    for item, day in ((ahead, "2026-12-20"), (gone, "2026-12-10")):
        assert (await client.put(f"{P}/ledger/open-items/{item}/chase", headers=owner, json={"promised_on": day})).status_code == 200

    blue = (await client.get(_draft(ahead), headers=owner)).json()["data"]
    assert blue["promise"] == {"state": "upcoming", "dates": ["2026-12-20"], "suggested": False}
    assert "20 Aralık 2026 tarihinde ödeme yapılacağını belirtmiştiniz" in blue["body"]
    yellow = (await client.get(_draft(gone), headers=owner)).json()["data"]
    assert yellow["promise"]["suggested"] is True and "earlier_reminder_not_recorded" not in {u["code"] for u in yellow["unknowns"]}

    rows = (await client.get(f"{P}/ledger/reminder-drafts/customers", headers=owner)).json()["data"]
    assert [(r["customer"], r["promise"]["suggested"]) for r in rows] == [("Sarı AŞ", True), ("Mavi AŞ", False)]   # the one still ahead is last


async def test_customers_with_nothing_overdue_are_not_listed_and_have_no_draft(client):
    owner, org_id, _ = await kullanici(client, "hat-bos@example.com")
    assert (await client.get(f"{P}/ledger/reminder-drafts/customers", headers=owner)).json()["data"] == []
    soon = await _item(client, org_id, n=1, counterparty="Mavi AŞ", due_date=date(2027, 1, 5))
    assert (await client.get(f"{P}/ledger/reminder-drafts/customers", headers=owner)).json()["data"] == []
    empty = (await client.get(_draft(soon), headers=owner)).json()["data"]
    assert (empty["item_count"], empty["body"], empty["basis"]) == (0, None, [])
    post = await client.post(f"{_draft(soon)[:-11]}/prepared", headers=owner, json={"tone": "nazik", "action": "copied"})
    assert post.status_code == 409
    nameless = await _item(client, org_id, n=2, counterparty=None, due_date=date(2026, 11, 1))
    assert (await client.get(_draft(nameless), headers=owner)).status_code == 404   # no customer to write to


async def test_preparing_a_draft_leaves_a_statement_and_the_history_says_prepared_not_sent(client):
    owner, org_id, _ = await kullanici(client, "hat-kayit@example.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", due_date=date(2026, 11, 12))
    url = f"{P}/ledger/open-items/{item}/reminder-draft/prepared"
    assert (await client.post(url, headers=owner, json={"tone": "nazik", "action": "gonderildi"})).status_code == 422
    assert (await client.post(url, headers=owner, json={"tone": "nazik", "action": "copied"})).status_code == 200

    data = (await client.get(_draft(item), headers=owner)).json()["data"]
    assert [(h["tone"], h["action"], h["item_count"], h["on"]) for h in data["history"]] == [("nazik", "copied", 1, "2026-12-15")]
    rows = (await client.get(f"{P}/ledger/reminder-drafts/customers", headers=owner)).json()["data"]
    assert rows[0]["last_prepared"] == {"on": "2026-12-15", "tone": "nazik", "action": "copied"}
    async with client._maker() as db:
        stored = (await db.execute(select(Decision).where(Decision.target_type == "customer_reminder"))).scalars().all()
    assert [(d.kind, d.outcome, d.decided_via) for d in stored] == [("owner_statement", "reminder_prepared", "human")]
    assert stored[0].after["verification"] == "owner_stated" and stored[0].evidence_refs == [{"type": "open_item", "id": item}]
    assert "gönder" not in str(stored[0].after).lower()
    # An earlier reminder is now on record: the second tone no longer flags it.
    second = (await client.get(_draft(item, "ikinci"), headers=owner)).json()["data"]
    assert "earlier_reminder_not_recorded" not in {u["code"] for u in second["unknowns"]}


async def test_who_may_prepare_a_draft_and_whose_items_they_are(client):
    owner, org_id, _ = await kullanici(client, "hat-rol@example.com")
    other, _, _ = await kullanici(client, "hat-baska@example.com")
    item = await _item(client, org_id, n=1, counterparty="Mavi AŞ", due_date=date(2026, 11, 12))
    url, listing = f"{P}/ledger/open-items/{item}/reminder-draft", f"{P}/ledger/reminder-drafts/customers"
    body = {"tone": "nazik", "action": "copied"}
    for role, ok in (("cfo", True), ("admin", True), ("analyst", False), ("viewer", False)):
        heads = await _member(client, f"hat-{role}@example.com", org_id, role)
        assert (await client.get(url, headers=heads)).status_code == (200 if ok else 403), role
        assert (await client.get(listing, headers=heads)).status_code == (200 if ok else 403), role
        assert (await client.post(f"{url}/prepared", headers=heads, json=body)).status_code == (200 if ok else 403), role
    # Another company: the same 404 as for any other item, for the draft and for the statement.
    assert (await client.get(url, headers=other)).status_code == 404
    assert (await client.post(f"{url}/prepared", headers=other, json=body)).status_code == 404
    assert (await client.get(f"{P}/ledger/open-items/nope/reminder-draft", headers=owner)).status_code == 404
    assert (await client.get(listing, headers=other)).json()["data"] == []
