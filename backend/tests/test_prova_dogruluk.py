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
    # A fact about the list, not an order to the owner (prova 4): no imperative in the title or the sentence.
    assert b.action_title.startswith("Vadesi geçmiş alacaklarda ilk sırada") and "arayın" not in b.sentence_action.lower()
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
    assert "ilk sırada" not in b.action_title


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


async def _proposal(
    client, email: str, direction: str, invoice_cents: int, bank_cents: int, due: date, description: str = "havale"
):
    """One open invoice and one bank movement of the same size (or smaller) with a bare 'havale': nothing but the amount
    links them, so the match is only PROPOSED."""
    headers, org_id, _ = await kullanici(client, email)
    async with client._maker() as db:
        db.add(_item(org_id, direction, "FT-455", "ÖRNEK FİRMA A.Ş.", invoice_cents, due, date(2026, 11, 20)))
        await db.commit()
    await _upload(
        client,
        org_id,
        {
            "amount_cents": bank_cents,
            "transaction_date": "2026-12-10",
            "type": "income" if direction == "receivable" else "expense",
            "description": description,
        },
        {"amount_cents": 40_000_000, "transaction_date": "2026-12-15", "type": "income", "description": "Bakiye"},
        meta=_statement("2026-12-15", 40_000_000),
    )
    return headers, org_id


async def _radar(client, org_id: str) -> dict:
    from app.services.cash_radar import compute_cash_radar

    async with client._maker() as db:
        return (await compute_cash_radar(db, org_id, anchor_date=ANCHOR)).to_dict()


def _figures(radar: dict) -> dict:
    """Everything the radar says except the listing of the unanswered match itself."""
    return {k: v for k, v in radar.items() if k not in ("bank_matched", "bank_matched_line")}


async def _answer(client, headers, action: str) -> None:
    proposed = (await client.get("/api/v1/ledger/settlements/proposed", headers=headers)).json()["data"]
    assert len(proposed) == 1
    res = await client.post(f"/api/v1/ledger/settlements/{proposed[0]['id']}/resolve", headers=headers, json={"action": action})
    assert res.status_code == 200, res.text


def _counted(radar: dict, direction: str) -> int:
    return sum(w["inflow_cents" if direction == "receivable" else "outflow_cents"] for w in radar["weeks"])


async def test_an_amount_only_proposal_on_a_payable_changes_no_figure_and_is_listed_with_the_honest_wording(client):
    headers, org_id = await _proposal(client, "oneri-borc@x.com", "payable", 8_000_000, 8_000_000, date(2026, 12, 20))
    proposed = await _radar(client, org_id)
    listed = proposed["bank_matched"]
    assert [(m["counterparty"], m["direction"], m["amount_cents"], m["week"]) for m in listed] == [
        ("ÖRNEK FİRMA A.Ş.", "payable", 8_000_000, 0)
    ]
    line = proposed["bank_matched_line"]
    assert "hâlâ sayılıyor" in line and "iki kez sayılmış olabilirler" in line and "onaylarsanız" in line
    assert "borç" in line and "alacak" not in line
    await _answer(client, headers, "reject")
    rejected = await _radar(client, org_id)
    assert rejected["bank_matched"] == [] and rejected["bank_matched_line"] is None
    assert _figures(proposed) == _figures(rejected)  # weeks, overdue lists, shortfall, totals: as with no proposal
    assert _counted(proposed, "payable") == 8_000_000


async def test_an_amount_only_proposal_on_a_receivable_changes_no_figure(client):
    headers, org_id = await _proposal(client, "oneri-alacak@x.com", "receivable", 19_000_000, 19_000_000, date(2026, 12, 21))
    proposed = await _radar(client, org_id)
    assert [(m["direction"], m["amount_cents"]) for m in proposed["bank_matched"]] == [("receivable", 19_000_000)]
    assert "alacak" in proposed["bank_matched_line"] and "borç" not in proposed["bank_matched_line"]
    await _answer(client, headers, "reject")
    rejected = await _radar(client, org_id)
    assert _figures(proposed) == _figures(rejected)
    assert _counted(proposed, "receivable") == 19_000_000
    assert [r["counterparty"] for w in proposed["weeks"] for r in w["receivables"]] == ["ÖRNEK FİRMA A.Ş."]


async def test_confirming_the_proposal_removes_the_amount_once(client):
    headers, org_id = await _proposal(client, "oneri-onay@x.com", "payable", 8_000_000, 8_000_000, date(2026, 12, 20))
    before = await _radar(client, org_id)
    await _answer(client, headers, "confirm")
    after = await _radar(client, org_id)
    assert after["bank_matched"] == [] and after["bank_matched_line"] is None
    assert _counted(before, "payable") - _counted(after, "payable") == 8_000_000
    assert [r for w in after["weeks"] for r in w["payables"]] == []


async def test_a_partial_proposal_counts_the_whole_remaining_amount_and_lists_only_the_matched_part(client):
    from sqlalchemy import select, update

    from app.models.open_item_match import OpenItemMatch

    _, org_id, _ = await kullanici(client, "oneri-kismi@x.com")
    async with client._maker() as db:
        item = _item(org_id, "payable", "FT-455", "ÖRNEK FİRMA A.Ş.", 8_000_000, date(2026, 12, 20), date(2026, 11, 20))
        db.add(item)
        await db.commit()
        item_id = (await db.execute(select(OpenItem.id).where(OpenItem.org_id == org_id))).scalar_one()
        db.add(OpenItemMatch(org_id=org_id, open_item_id=item_id, ledger_row_id="row-partial", amount_cents=3_000_000,
                             method="test", status="proposed", matched_on=date(2026, 12, 10)))
        await db.commit()
    proposed = await _radar(client, org_id)
    assert [m["amount_cents"] for m in proposed["bank_matched"]] == [3_000_000]
    assert _counted(proposed, "payable") == 8_000_000
    async with client._maker() as db:
        await db.execute(update(OpenItemMatch).where(OpenItemMatch.org_id == org_id).values(status="rejected"))
        await db.commit()
    rejected = await _radar(client, org_id)
    assert rejected["bank_matched"] == [] and _figures(proposed) == _figures(rejected)


async def test_the_monday_briefing_says_next_to_the_balance_that_it_counts_the_unanswered_amounts(client):
    headers, org_id = await _proposal(client, "oneri-bulten@x.com", "payable", 8_000_000, 8_000_000, date(2026, 12, 20))
    async with client._maker() as db:
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    note = briefing.unanswered_match_note
    assert "bankada eşleşme önerisi bekleyen" in note and "borç" in note and "alacak" not in note
    assert "iki kez sayılmış olabilir" in note and "onaylarsanız bu tutar çıkarılır" in note
    # No second headline balance: rejecting the match leaves the same balance and takes the note away.
    await _answer(client, headers, "reject")
    async with client._maker() as db:
        again = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    assert again.end_balance_cents == briefing.end_balance_cents and again.unanswered_match_note == ""
