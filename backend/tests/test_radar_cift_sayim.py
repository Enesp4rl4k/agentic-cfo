"""Nakit radarı: bir yükümlülük, bir satır. Ekstreden bulunan düzenli ödeme ile vergi takvimi (ya da açık fatura) aynı
ödemeyi iki kez saymaz; karar verilemeyen çift gizlenmez, ikisi de sayılır ve "aynı ödeme olabilir" diye işaretlenir."""

from __future__ import annotations

from collections import Counter
from datetime import date

import pytest_asyncio

from app.models.open_item import OpenItem
from app.services.cash_radar import compute_cash_radar
from app.services.radar_obligations import DUPLICATE_NOTE, SRC_CALENDAR, SRC_INVOICE, SRC_STATEMENT
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement as _statement
from tests.radar_helpers import upload as _upload

ANCHOR = date(2025, 2, 1)
MONTHS = ("2024-11", "2024-12", "2025-01")


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _pay(description: str, cents: int, day: str, counterparty: str | None = None) -> dict:
    row = {"amount_cents": cents, "type": "expense", "category": "tax", "description": description, "transaction_date": day}
    return row | ({"counterparty": counterparty} if counterparty else {})


def _tax_history() -> list[dict]:
    """KDV (28th), Muhtasar (26th) and SGK (last day) paid in three months, as a company's statements show them."""
    last = {"2024-11": "30", "2024-12": "31", "2025-01": "31"}
    return [
        row
        for m in MONTHS
        for row in (
            _pay("GİB KDV BEYANNAME ÖDEMESİ", 94_000_00, f"{m}-28"),
            _pay("GİB MUHTASAR STOPAJ ÖDEMESİ", 52_000_00, f"{m}-26"),
            _pay("SGK PRİM ÖDEMESİ", 121_000_00, f"{m}-{last[m]}"),
        )
    ]


async def _radar(client, org_id):
    async with client._maker() as db:
        return await compute_cash_radar(db, org_id, anchor_date=ANCHOR)


def _rows(radar):
    return [item for week in radar.weeks for item in week.payables]


def assert_one_obligation_one_row(radar) -> None:
    """The property: a week's outflow is the sum of its distinct rows, and no row (id) or (id, source) is counted twice."""
    rows = _rows(radar)
    ids = Counter(r["id"] for r in rows)
    assert [i for i, n in ids.items() if n > 1] == []
    pairs = Counter((r["id"], s) for r in rows for s in r["sources"])
    assert [p for p, n in pairs.items() if n > 1] == []
    for week in radar.weeks:
        assert week.outflow_cents == sum(p["amount_cents"] for p in week.payables)
        assert len({p["id"] for p in week.payables}) == len(week.payables)


async def test_tax_paid_in_statements_is_one_row_per_month_not_two(client):
    _, org_id, _ = await kullanici(client, "cift_vergi@example.com")
    await _upload(client, org_id, *_tax_history(), meta=_statement("2025-01-31", 900_000_00))

    radar = await _radar(client, org_id)

    rows = [r for r in _rows(radar) if r["instrument"] in ("tax", "recurring")]
    assert {r["instrument"] for r in rows} == {"tax"}  # no second, "recurring" copy of a tax payment
    by_kind_month = Counter((r["basis_inputs"]["tax_type"], r["expected_date"][:7]) for r in rows)
    assert max(by_kind_month.values()) == 1
    assert all(r["sources"] == [SRC_STATEMENT, SRC_CALENDAR] for r in rows)
    assert all(r["possible_duplicate_of"] == [] for r in rows)
    # The statement's amount on the calendar's due day.
    sgk = next(r for r in rows if r["basis_inputs"]["tax_type"] == "sgk")
    assert sgk["amount_cents"] == 121_000_00
    assert radar.recurring_payables_cents == 0
    assert radar.tax_obligations_cents == sum(r["amount_cents"] for r in rows)
    assert_one_obligation_one_row(radar)


async def test_same_kind_with_two_candidates_is_not_merged_but_flagged(client):
    """Two different SGK-named series and one calendar entry: which is "the" SGK payment cannot be told. Both are counted, flagged."""
    _, org_id, _ = await kullanici(client, "cift_belirsiz@example.com")
    extra = [_pay("SGK TEŞVİK TAMAMLAYICI PRİM", 20_000_00, f"{m}-30") for m in MONTHS]
    await _upload(client, org_id, *_tax_history(), *extra, meta=_statement("2025-01-31", 900_000_00))

    radar = await _radar(client, org_id)

    flagged = [r for r in _rows(radar) if r["possible_duplicate_of"]]
    assert flagged, "an undecidable pair must be shown, not hidden"
    assert {r["duplicate_note"] for r in flagged} == {DUPLICATE_NOTE}
    assert {r["instrument"] for r in flagged} >= {"recurring", "tax"}
    assert all(len(r["sources"]) == 1 for r in flagged)  # nothing was merged
    assert_one_obligation_one_row(radar)


async def test_rent_invoice_open_for_the_same_month_replaces_the_projected_rent(client):
    _, org_id, _ = await kullanici(client, "cift_kira@example.com")
    rent = [_pay("KİRA ÖDEMESİ - MERKEZ OFİS", 25_000_00, f"{m}-05", "Mal Sahibi A.Ş.") for m in MONTHS]
    await _upload(client, org_id, *rent, meta=_statement("2025-01-31", 300_000_00))
    async with client._maker() as db:
        db.add(
            OpenItem(
                org_id=org_id, direction="payable", instrument="invoice", document_id="KIRA-2025-02",
                counterparty="Mal Sahibi A.Ş.", description="Şubat kira faturası", amount_cents=25_000_00,
                issue_date=date(2025, 1, 25), due_date=date(2025, 2, 5), status="open",
            )
        )
        await db.commit()

    radar = await _radar(client, org_id)

    feb = [r for r in _rows(radar) if r["expected_date"].startswith("2025-02") and "kira" in (r["description"] or "").lower()]
    assert len(feb) == 1
    assert feb[0]["instrument"] == "invoice"
    assert feb[0]["sources"] == [SRC_INVOICE, SRC_STATEMENT]
    assert feb[0]["amount_cents"] == 25_000_00
    # The months with no invoice yet still carry the projected rent.
    assert any(r["instrument"] == "recurring" and r["expected_date"].startswith("2025-03") for r in _rows(radar))
    assert_one_obligation_one_row(radar)


async def test_rent_invoice_with_a_different_amount_is_flagged_not_merged(client):
    _, org_id, _ = await kullanici(client, "cift_kira_fark@example.com")
    rent = [_pay("KİRA ÖDEMESİ - MERKEZ OFİS", 25_000_00, f"{m}-05", "Mal Sahibi A.Ş.") for m in MONTHS]
    await _upload(client, org_id, *rent, meta=_statement("2025-01-31", 300_000_00))
    async with client._maker() as db:
        db.add(
            OpenItem(
                org_id=org_id, direction="payable", instrument="invoice", document_id="KIRA-2025-02-B",
                counterparty="Mal Sahibi A.Ş.", description="Şubat kira + aidat", amount_cents=40_000_00,
                issue_date=date(2025, 1, 25), due_date=date(2025, 2, 5), status="open",
            )
        )
        await db.commit()

    radar = await _radar(client, org_id)

    feb = [r for r in _rows(radar) if r["expected_date"].startswith("2025-02") and r["possible_duplicate_of"]]
    assert {r["instrument"] for r in feb} == {"invoice", "recurring"}
    assert_one_obligation_one_row(radar)


async def test_promises_and_cheques_are_not_a_second_source(client):
    """A promised day is never an inflow and a cheque is its own open item: neither adds a second row for the invoice."""
    _, org_id, _ = await kullanici(client, "cift_cek@example.com")
    await _upload(client, org_id, meta=_statement("2025-01-31", 100_000_00))
    async with client._maker() as db:
        db.add(
            OpenItem(
                org_id=org_id, direction="receivable", instrument="invoice", document_id="F-1", counterparty="Müşteri A",
                amount_cents=50_000_00, issue_date=date(2025, 1, 5), due_date=date(2025, 2, 10), status="open",
            )
        )
        await db.commit()

    radar = await _radar(client, org_id)

    inflows = [r for w in radar.weeks for r in w.receivables]
    assert [r["id"] for r in inflows].count(inflows[0]["id"]) == 1
    assert sum(w.inflow_cents for w in radar.weeks) == 50_000_00
    assert_one_obligation_one_row(radar)


async def test_a_merged_tax_row_is_still_a_tax_for_the_proposals(client):
    """Öneri türü (gap_proposals) birleştirilmiş vergi satırında da vergi: satıcıya vade uzatımı önerilmez."""
    from app.services import gap_proposals as gp

    _, org_id, _ = await kullanici(client, "cift_oneri@example.com")
    await _upload(client, org_id, *_tax_history(), meta=_statement("2025-01-31", 900_000_00))
    radar = await _radar(client, org_id)
    sgk = next(r for r in _rows(radar) if r["basis_inputs"].get("tax_type") == "sgk")
    assert sgk["sources"] == [SRC_STATEMENT, SRC_CALENDAR]
    assert gp.payable_kind(sgk["instrument"], sgk["counterparty"], sgk["description"]) == gp.TAX
    assert gp.institution(sgk["counterparty"], sgk["description"]) == "SGK ödemesi"
