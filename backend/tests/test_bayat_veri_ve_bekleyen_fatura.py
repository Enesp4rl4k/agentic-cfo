"""Stale balance: every figure that starts from the balance is missing, not a number (`radar_verdict.balance_figures`).
Held open invoices and overdue receivables are said with their counts, never as "yok" (`held_open_invoices`,
`radar_inflow_scope.overdue_line`)."""
from __future__ import annotations

from datetime import date

import pytest_asyncio

from app.services.cash_radar import compute_cash_radar
from app.services.radar_inflow_scope import overdue_line
from app.services.radar_verdict import GAP, STALE, balance_figures, runway_unknown_sentence
from app.services.runway import STALE_BALANCE, can_project, runway_alert, runway_line
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement_meta as _stmt
from tests.radar_helpers import upload
from tests.test_radar_basis import _open_item

TODAY = date(2026, 12, 16)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _statement(client, org_id: str, end: str) -> None:
    await upload(client, org_id, meta=_stmt(f"{end[:8]}01", end, 100_000_00, 100_000_00, identity="iban:TR000000000000000000000001"), filename="a.csv")


def test_one_function_decides_whether_balance_figures_exist() -> None:
    assert balance_figures(False, False, None, None)["reason"] == "no_balance"
    assert balance_figures(True, True, "2026-12-08", 8)["available"] is False
    assert balance_figures(True, False, "2026-12-09", 7) == {"available": True, "reason": None, "text": None}
    assert "bilinmiyor" in runway_unknown_sentence("2026-12-08", 8)
    assert "8 gün önce" in runway_unknown_sentence("2026-12-08", 8)


async def test_the_boundary_seven_days_is_a_verdict_eight_is_not(client) -> None:
    _, org_id, _ = await kullanici(client, "bayat1@example.com")
    await _statement(client, org_id, "2026-12-09")  # exactly 7 days before TODAY
    await _open_item(client, org_id, "payable", date(2026, 12, 18), 500_000_00, "F-1")
    async with client._maker() as db:
        seven = await compute_cash_radar(db, org_id, anchor_date=TODAY)
        eight = await compute_cash_radar(db, org_id, anchor_date=date(2026, 12, 17))
    assert seven.verdict["state"] == GAP
    assert seven.shortfall is not None
    assert seven.runway["status"] != STALE_BALANCE
    assert eight.verdict["state"] == STALE
    assert eight.shortfall is None


async def test_a_stale_radar_has_no_runway_figure_no_gap_note_and_no_projection(client) -> None:
    _, org_id, _ = await kullanici(client, "bayat2@example.com")
    await _statement(client, org_id, "2026-12-08")
    await _open_item(client, org_id, "payable", date(2026, 12, 18), 500_000_00, "F-1")
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=TODAY)
    block = radar.runway
    assert block["status"] == STALE_BALANCE
    assert block["runway_months"] is None
    assert not block.get("gap_note")
    assert block["message"].startswith("Nakit pisti: bilinmiyor — son ekstre 8 gün önce")
    assert runway_line(block) == block["message"]
    assert not can_project(block)
    assert runway_alert(block)["level"] == "info"


def test_overdue_rule_is_said_with_counts_and_amounts() -> None:
    line = overdue_line(2, 96_250_00, 1, 54_824_00, "TRY")
    assert line.startswith("Vadesi geçmiş 2 alacak (")
    assert "girişlere eklenmedi: ne zaman tahsil edileceği bilinmiyor." in line
    assert "Vadesi geçmiş 1 borç (" in line
    assert line.endswith("bu haftanın çıkışına yazıldı.")
    assert overdue_line(0, 0, 0, 0, "TRY") is None


async def test_overdue_receivable_is_outside_the_inflows_overdue_payable_is_in_week_one(client) -> None:
    _, org_id, _ = await kullanici(client, "bayat3@example.com")
    await _statement(client, org_id, "2026-12-15")
    await _open_item(client, org_id, "receivable", date(2026, 12, 1), 96_250_00, "S-1")
    await _open_item(client, org_id, "payable", date(2026, 12, 2), 54_824_00, "A-1")
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=TODAY)
    assert len(radar.overdue_receivables) == 1
    assert radar.weeks[0].inflow_cents == 0
    assert radar.weeks[0].outflow_cents == 54_824_00
    line = radar.inflow_scope["overdue_line"]
    assert "Vadesi geçmiş 1 alacak" in line
    assert "Vadesi geçmiş 1 borç" in line
    assert line in radar.inflow_scope["text"]
