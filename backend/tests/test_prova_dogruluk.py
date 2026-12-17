"""Pilot rehearsal 2026-12-17: places where the product told a company owner more (or something else) than the records say.

Each test is one line of the rehearsal, built from the invented company "Örnek Pilot Gıda": a late customer, a payroll
item seven weeks away, and a week whose headline leans on an invoice from the customer who is already late.
"""

from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.models.open_item import OpenItem
from app.services.monday_briefing import assemble_monday_briefing
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement as _statement
from tests.radar_helpers import upload as _upload

ANCHOR = date(2026, 12, 17)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _item(
    org_id: str,
    direction: str,
    number: str,
    who: str,
    cents: int,
    due: date,
    issue: date = date(2026, 10, 1),
) -> OpenItem:
    return OpenItem(
        org_id=org_id,
        direction=direction,
        document_id=number,
        counterparty=who,
        amount_cents=cents,
        issue_date=issue,
        due_date=due,
        description=number,
    )


async def _company(client, email: str, *, extra: list[OpenItem] | None = None):
    """362.299,50 in the bank; Örnek Market is 22 days late on 215.000 and owes 190.000 due on Monday-week; Restoran Lezzet
    is 12 days late on 62.400; 165.000 payroll-like payable seven weeks away that drives the only gap."""
    _, org_id, _ = await kullanici(client, email)
    await _upload(
        client,
        org_id,
        {
            "amount_cents": 36_229_950,
            "transaction_date": "2026-12-15",
            "type": "income",
            "description": "Bakiye",
        },
        meta=_statement("2026-12-15", 36_229_950),
    )
    async with client._maker() as db:
        db.add_all(
            [
                _item(
                    org_id,
                    "receivable",
                    "FT-412",
                    "ÖRNEK MARKET ZİNCİRİ A.Ş.",
                    21_500_000,
                    date(2026, 11, 25),
                ),
                _item(
                    org_id,
                    "receivable",
                    "FT-455",
                    "ÖRNEK MARKET ZİNCİRİ A.Ş.",
                    19_000_000,
                    date(2026, 12, 21),
                ),
                _item(
                    org_id,
                    "receivable",
                    "FT-431",
                    "RESTORAN LEZZET LTD.",
                    6_240_000,
                    date(2026, 12, 5),
                ),
                _item(org_id, "receivable", "FT-460", "KÜÇÜK BÜFE", 2_450_000, date(2026, 12, 22)),
                _item(
                    org_id,
                    "payable",
                    "FA-3302",
                    "AMBALAJ SANAYİ A.Ş.",
                    3_890_050,
                    date(2026, 12, 18),
                ),
                _item(
                    org_id,
                    "payable",
                    "FA-9000",
                    "PERSONEL MAAŞ ÖDEMESİ",
                    80_000_000,
                    date(2027, 2, 2),
                ),
                *(extra or []),
            ]
        )
        await db.commit()
    return org_id


# ── 3. who to call ────────────────────────────────────────────────────────────


async def test_the_one_action_is_the_largest_overdue_receivable_not_a_payment_seven_weeks_away(
    client,
):
    org_id = await _company(client, "kimi-aramali@x.com")
    async with client._maker() as db:
        b = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    assert b.action_type == "collection_followup"
    assert "ÖRNEK MARKET" in b.action_title and "Personel" not in b.action_title
    assert b.action_amount_cents == 21_500_000
    assert "22 gün" in b.action_detail
    # The rule is on the screen in one line, and the second in line is named by it.
    assert "önce en büyük tutar, eşitse en çok gün geciken" in b.action_detail
    assert "RESTORAN LEZZET" in b.action_detail and "12 gün" in b.action_detail
    # The future gap stays, as context, and is not called the week's work.
    assert "7. hafta" in b.sentence_action and "Personel" not in b.action_title
    assert b.sentence_action.index("ÖRNEK MARKET") < b.sentence_action.index("7. hafta")
    assert [i["id"] for i in b.action_items] and b.action_items[0]["amount_cents"] == 21_500_000


async def test_with_nothing_overdue_the_future_gap_still_leads(client):
    _, org_id, _ = await kullanici(client, "gecikme-yok@x.com")
    await _upload(
        client,
        org_id,
        {
            "amount_cents": 10_000_000,
            "transaction_date": "2026-12-15",
            "type": "income",
            "description": "Bakiye",
        },
        meta=_statement("2026-12-15", 10_000_000),
    )
    async with client._maker() as db:
        db.add(
            _item(org_id, "payable", "FA-1", "PERSONEL MAAŞ ÖDEMESİ", 80_000_000, date(2027, 2, 2))
        )
        await db.commit()
        b = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    assert b.action_type != "collection_followup"
    assert "Önce arayın" not in b.action_title


# ── 4. the Monday headline ────────────────────────────────────────────────────


async def test_the_headline_says_which_part_of_the_inflow_comes_from_a_customer_who_is_late_now(
    client,
):
    org_id = await _company(client, "baslik@x.com")
    async with client._maker() as db:
        b = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    assert b.late_payer_inflow_cents == 19_000_000 and b.late_payer_days == 22
    assert b.late_payer_names == ["ÖRNEK MARKET ZİNCİRİ A.Ş."]
    assert b.end_balance_without_late_cents == b.end_balance_cents - 19_000_000
    s1 = b.sentence_radar
    assert (
        "190.000,00" in s1
        and "şu an 22 gün gecikmesi olan müşteriden" in s1
        and "ÖRNEK MARKET" in s1
    )
    assert "vadesinde" in s1  # the assumption is named: it is counted on its due date
    assert (
        f"{(b.end_balance_cents - 19_000_000) / 100:,.2f}".replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
        in s1
    )
    assert "beklenmektedir" not in s1  # no reassuring verb for a figure resting on a late payer


async def test_a_week_without_a_late_payer_keeps_its_plain_headline(client):
    _, org_id, _ = await kullanici(client, "temiz@x.com")
    await _upload(
        client,
        org_id,
        {
            "amount_cents": 10_000_000,
            "transaction_date": "2026-12-15",
            "type": "income",
            "description": "Bakiye",
        },
        meta=_statement("2026-12-15", 10_000_000),
    )
    async with client._maker() as db:
        db.add(
            _item(org_id, "receivable", "FT-1", "DÜZENLİ MÜŞTERİ", 2_000_000, date(2026, 12, 21))
        )
        await db.commit()
        b = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    assert b.late_payer_inflow_cents == 0 and b.late_payer_names == []
    assert "gecikmesi olan müşteri" not in b.sentence_radar


# ── 2. a bank match nobody confirmed ──────────────────────────────────────────


async def _paid_supplier(client, email: str):
    """Anadolu Un's 140.000 is open; the bank statement shows 140.000 leaving to ANADOLU UN on 10 Aralık."""
    headers, org_id, _ = await kullanici(client, email)
    async with client._maker() as db:
        db.add(
            _item(
                org_id,
                "payable",
                "FA-8841",
                "ANADOLU UN SANAYİ",
                14_000_000,
                date(2026, 12, 29),
                date(2026, 11, 28),
            )
        )
        await db.commit()
    await _upload(
        client,
        org_id,
        {
            "amount_cents": 14_000_000,
            "transaction_date": "2026-12-10",
            "type": "expense",
            "description": "ANADOLU UN SANAYI havale",
        },
        {
            "amount_cents": 40_000_000,
            "transaction_date": "2026-12-15",
            "type": "income",
            "description": "Bakiye",
        },
        meta=_statement("2026-12-15", 40_000_000),
    )
    return headers, org_id


async def test_a_rule_settled_invoice_is_listed_as_assumed_paid_with_its_basis_and_can_be_taken_back(
    client,
):
    headers, _org = await _paid_supplier(client, "varsayilan@x.com")
    listed = (await client.get("/api/v1/ledger/settlements/assumed", headers=headers)).json()[
        "data"
    ]
    assert len(listed) == 1
    row = listed[0]
    assert (
        row["counterparty"] == "ANADOLU UN SANAYİ"
        and row["amount_cents"] == 14_000_000
        and row["currency"] == "TRY"
    )
    assert row["direction"] == "payable" and row["matched_on"] == "2026-12-10"
    assert row["decided_by_person"] is False  # nobody confirmed it: a built-in rule did
    assert row["basis"] == "counterparty_and_amount"
    radar = (await client.get("/api/v1/ledger/cash-radar", headers=headers)).json()["data"]
    assert all(
        p["counterparty"] != "ANADOLU UN SANAYİ" for w in radar["weeks"] for p in w["payables"]
    )  # left the radar

    undone = await client.post(f"/api/v1/ledger/settlements/{row['id']}/undo", headers=headers)
    assert undone.status_code == 200
    assert (await client.get("/api/v1/ledger/settlements/assumed", headers=headers)).json()[
        "data"
    ] == []
    radar = (await client.get("/api/v1/ledger/cash-radar", headers=headers)).json()["data"]
    assert any(
        p["counterparty"] == "ANADOLU UN SANAYİ" for w in radar["weeks"] for p in w["payables"]
    )  # visible again


async def test_a_confirmed_by_a_person_match_is_not_listed_as_assumed(client):
    headers, org_id = await _paid_supplier(client, "onayli@x.com")
    from sqlalchemy import update

    from app.models.open_item_match import OpenItemMatch

    async with client._maker() as db:
        await db.execute(
            update(OpenItemMatch).where(OpenItemMatch.org_id == org_id).values(decided_by="someone")
        )
        await db.commit()
    assert (await client.get("/api/v1/ledger/settlements/assumed", headers=headers)).json()[
        "data"
    ] == []


async def test_an_invoice_with_a_proposed_bank_match_stays_visible_and_is_not_counted_twice(client):
    """190.000 arrives in the bank on 10 Aralık with a bare 'havale': the amount fits one invoice, nothing else says so."""
    headers, org_id, _ = await kullanici(client, "onerilen@x.com")
    async with client._maker() as db:
        db.add(
            _item(
                org_id,
                "receivable",
                "FT-455",
                "ÖRNEK MARKET ZİNCİRİ A.Ş.",
                19_000_000,
                date(2026, 12, 21),
                date(2026, 11, 20),
            )
        )
        await db.commit()
    await _upload(
        client,
        org_id,
        {
            "amount_cents": 19_000_000,
            "transaction_date": "2026-12-10",
            "type": "income",
            "description": "havale",
        },
        {
            "amount_cents": 40_000_000,
            "transaction_date": "2026-12-15",
            "type": "income",
            "description": "Bakiye",
        },
        meta=_statement("2026-12-15", 40_000_000),
    )
    radar = (await client.get("/api/v1/ledger/cash-radar", headers=headers)).json()["data"]
    week_receivables = [r for w in radar["weeks"] for r in w["receivables"]]
    assert week_receivables == []  # not forecast a second time
    assert sum(w["inflow_cents"] for w in radar["weeks"]) == 0
    listed = radar["bank_matched"]
    assert [(m["counterparty"], m["amount_cents"], m["currency"]) for m in listed] == [
        ("ÖRNEK MARKET ZİNCİRİ A.Ş.", 19_000_000, "TRY")
    ]
    assert listed[0]["direction"] == "receivable" and listed[0]["matched_on"] == "2026-12-10"
    assert "Bankada eşleşen ödeme var, onaylayın" in radar["bank_matched_line"]
