"""Radar: girişlerin kapsamı ve iki ölçünün (nakit pisti, tarihli açık) birbirini yalanlamaması.

Radar yeni satış taşımaz; yalnız kayıtlı açık alacakları taşır. Açık/negatif hafta söylenen her yerde bunun neyi
kapsadığı (kalem sayısı ve toplam) yanında yazılır; kayıtlı alacak yoksa açık bir tahmin gibi söylenmez."""

from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.models.open_item import OpenItem
from app.services.cash_radar import compute_cash_radar
from app.services.monday_briefing import assemble_monday_briefing
from app.services.radar_inflow_scope import NO_RECEIVABLES, STATEMENT
from app.services.radar_runway_note import annotate_runway
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import BURN, statement_meta, upload

ANCHOR = date(2026, 4, 6)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _company(client, tag: str, *, receivable_cents: int = 0) -> str:
    _, org_id, _ = await kullanici(client, f"{tag}@example.com")
    await upload(client, org_id, *BURN, filename="ekstre.pdf", meta=statement_meta("2026-01-01", "2026-03-31", 170_000_00, 120_000_00))
    async with client._maker() as db:
        db.add(OpenItem(org_id=org_id, direction="payable", instrument="invoice", document_id="T-1", counterparty="Tedarikçi",
                        amount_cents=200_000_00, issue_date=date(2026, 4, 1), due_date=date(2026, 4, 20), status="open"))
        if receivable_cents:
            db.add(OpenItem(org_id=org_id, direction="receivable", instrument="invoice", document_id="A-1", counterparty="Müşteri",
                            amount_cents=receivable_cents, issue_date=date(2026, 4, 1), due_date=date(2026, 4, 25), status="open"))
        await db.commit()
    return org_id


async def test_no_receivables_says_so_and_does_not_predict(client):
    org_id = await _company(client, "g1")
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
        briefing = await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)
    scope = radar.inflow_scope
    assert scope is not None and scope["none_recorded"] and scope["included_count"] == 0
    assert scope["no_receivables"] == "Kayıtlı alacak yok; yalnızca bilinen ödemeler düşüldü."
    assert scope["statement"] == STATEMENT and "yeni satışlar dahil değil" in STATEMENT
    assert radar.shortfall is not None
    # The mail / print text carries the same sentences, from the same data.
    assert NO_RECEIVABLES in briefing.full_text and STATEMENT in briefing.full_text


async def test_with_receivables_the_count_and_total_stand_next_to_the_claim(client):
    org_id = await _company(client, "g2", receivable_cents=10_000_00)
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    scope = radar.inflow_scope
    assert scope is not None and not scope["none_recorded"] and scope["no_receivables"] is None
    assert (scope["included_count"], scope["included_cents"], scope["currency"]) == (1, 10_000_00, "TRY")
    assert scope["included_line"] == "Dahil edilen girişler: 1 kalem, ₺10.000,00."
    assert STATEMENT in scope["text"] and NO_RECEIVABLES not in scope["text"]


async def test_runway_says_how_it_was_measured_and_points_to_the_earlier_gap(client):
    """Nakit pisti (4,0 ay, ortalama net çıkış) ile 3. haftadaki tarihli açık yan yana: ikisi de yöntemini söyler."""
    org_id = await _company(client, "g3")
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=ANCHOR)
    runway = radar.runway
    assert runway is not None and runway["runway_months"] == 4.0
    assert runway["method_note"] == "Son 3 ayın ortalama net çıkışına göre; tarihli ödemeleri saymaz."
    assert radar.shortfall is not None and runway["gap_before_runway"] is True
    assert f"{radar.shortfall.week}. haftada" in runway["gap_note"] and "daha erken" in runway["gap_note"]
    # Said to the owner in the briefing too, next to the runway figure.
    async with client._maker() as db:
        text = (await assemble_monday_briefing(db, org_id, anchor_date=ANCHOR)).runway_line
    assert runway["method_note"] in text and runway["gap_note"] in text


def test_runway_without_a_gap_is_still_labelled_but_points_nowhere():
    out = annotate_runway({"status": "computed", "runway_months": 4.0, "months_used": 3}, None, None, ANCHOR, False)
    assert out["method_note"] and out["gap_note"] is None and out["gap_before_runway"] is False


def test_a_gap_later_than_the_runway_is_not_called_earlier():
    out = annotate_runway({"status": "computed", "runway_months": 1.0, "months_used": 3}, 10, date(2026, 6, 8), ANCHOR, False)
    assert out["gap_before_runway"] is False and "daha erken" not in out["gap_note"]


def test_a_gap_with_no_recorded_receivables_is_not_phrased_as_a_prediction():
    out = annotate_runway({"status": "computed", "runway_months": None, "months_used": 3}, 7, date(2026, 5, 18), ANCHOR, True)
    assert "eksiye iniyor" not in out["gap_note"] and "eksi görünüyor" in out["gap_note"]


def test_a_runway_that_measured_nothing_gets_no_method_note():
    block = {"status": "insufficient_history", "runway_months": None}
    assert annotate_runway(block, 3, date(2026, 4, 20), ANCHOR, False) == block
