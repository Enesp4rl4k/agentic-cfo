"""The cash radar's CSV: the radar's own figures, one currency per line, a dash stays empty, one company only."""
from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime, timedelta

import pytest_asyncio

from app.core.clock import business_today
from app.models.open_item import OpenItem
from app.services.cash_radar_csv import radar_csv
from app.services.cash_radar_unavailable import unavailable_radar
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import BURN, statement_meta, upload

RADAR = "/api/v1/ledger/cash-radar"
CSV = "/api/v1/ledger/cash-radar.csv"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _lines(content: bytes) -> list[list[str]]:
    assert content.startswith(b"\xef\xbb\xbf")  # BOM: Excel reads the Turkish letters
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))


def _table(lines: list[list[str]]) -> list[dict[str, str]]:
    start = next(i for i, row in enumerate(lines) if row and row[0] == "Hafta")
    out = []
    for row in lines[start + 1 :]:
        if not row:
            break
        out.append(dict(zip(lines[start], row, strict=True)))
    return out


def _item(org_id: str, tag: str, direction: str, cents: int, currency: str, days: int) -> OpenItem:
    today = business_today()
    return OpenItem(
        org_id=org_id, direction=direction, instrument="invoice", document_id=f"INV-{tag}",
        counterparty=f"Müşteri {tag}", amount_cents=cents, paid_cents=0, currency=currency,
        issue_date=today - timedelta(days=5), due_date=today + timedelta(days=days), status="open",
    )


async def _with_balance(client, org_id: str) -> None:
    today = business_today()
    meta = statement_meta(
        (today - timedelta(days=90)).isoformat(), today.isoformat(), 100_000_00, 50_000_00,
    )
    await upload(client, org_id, *BURN, meta=meta)


async def test_csv_is_the_radar_and_never_adds_currencies(client) -> None:
    owner, org_a, _ = await kullanici(client, "owner-a@radar-a.example.com")
    await _with_balance(client, org_a)
    async with client._maker() as db:
        db.add_all([
            _item(org_a, "TL", "receivable", 1_000_00, "TRY", 3),
            _item(org_a, "USD", "receivable", 7_000_00, "USD", 3),
        ])
        await db.commit()
    radar = (await client.get(RADAR, headers=owner)).json()["data"]
    resp = await client.get(CSV, headers=owner)

    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    assert f"nakit-radari-{radar['anchor_date']}.csv" in resp.headers["content-disposition"]
    lines = _lines(resp.content)
    weeks = _table(lines)
    assert len(weeks) == len(radar["weeks"]) == 13
    assert {w["Para birimi"] for w in weeks} == {"TRY"}
    for row, week in zip(weeks, radar["weeks"], strict=True):
        assert row["Bakiye"] == f"{week['end_balance_cents'] / 100:.2f}"
        assert row["Giriş"] == (f"{week['inflow_cents'] / 100:.2f}" if week["inflow_cents"] else "")
        assert row["Çıkış"] == (f"{week['outflow_cents'] / 100:.2f}" if week["outflow_cents"] else "")
    assert weeks[0]["Giriş"] == "1000.00"  # the dollars are in no lira figure
    assert "8000.00" not in resp.text
    assert any(row and row[0] == "Not" and "USD" in row[1] for row in lines)  # and they are said, with their code
    assert any(row[:1] == ["Ekstre tarihi"] and row[1] == business_today().isoformat() for row in lines)
    assert any(row and row[0] == "Nakit Radarı" and "açık faturalar" in row[1] for row in lines)
    # What was not entered is named in the screen's words, not in the server's codes.
    partial = next(row[1] for row in lines if row[:1] == ["Not"] and row[1].startswith("Girilmeyen"))
    assert partial.startswith("Girilmeyen ödemeler: kira, maaş, vergi.")


async def test_a_side_with_nothing_is_empty_not_zero_and_signs_are_kept(client) -> None:
    owner, org_a, _ = await kullanici(client, "owner-e@radar-empty.example.com")
    await _with_balance(client, org_a)
    async with client._maker() as db:
        db.add(_item(org_a, "BIG", "payable", 90_000_00, "TRY", 10))
        await db.commit()
    weeks = _table(_lines((await client.get(CSV, headers=owner)).content))
    assert weeks[0]["Giriş"] == "" and weeks[0]["Giriş içinde çek"] == "" and weeks[0]["Giriş tahmini"] == ""
    assert weeks[1]["Çıkış"] == "90000.00"  # an outflow is written as the radar says it, unsigned
    assert weeks[1]["Bakiye"].startswith("-")  # and a balance below zero keeps its sign


async def test_without_a_bank_balance_the_column_is_movement_and_no_balance_is_invented(client) -> None:
    owner, org_a, _ = await kullanici(client, "owner-n@radar-nobal.example.com")
    async with client._maker() as db:
        db.add(_item(org_a, "A", "receivable", 500_00, "TRY", 3))
        await db.commit()
    lines = _lines((await client.get(CSV, headers=owner)).content)
    assert next(r for r in lines if r[:1] == ["Başlangıç nakdi"]) == ["Başlangıç nakdi", "", ""]
    assert "Birikmiş hareket" in _table(lines)[0] and "Bakiye" not in _table(lines)[0]


async def test_who_may_download_and_only_their_own_company(client) -> None:
    owner, org_a, _ = await kullanici(client, "owner-o@radar-own.example.com")
    other, org_b, _ = await kullanici(client, "owner-x@radar-other.example.com")
    viewer, org_v, _ = await kullanici(client, "viewer-v@radar-view.example.com", role="viewer")
    async with client._maker() as db:
        db.add_all([
            _item(org_a, "AAA", "receivable", 111_00, "TRY", -40),
            _item(org_b, "ZZOTHER", "receivable", 999_00, "TRY", -40),
            _item(org_v, "VVV", "receivable", 222_00, "TRY", -40),
        ])
        await db.commit()
    mine = await client.get(CSV, headers=owner)
    assert "Müşteri AAA" in mine.text and "ZZOTHER" not in mine.text and "999.00" not in mine.text
    assert "Müşteri ZZOTHER" in (await client.get(CSV, headers=other)).text
    read_only = await client.get(CSV, headers=viewer)  # the accountant reads the radar, so also its file
    assert read_only.status_code == 200 and "Müşteri VVV" in read_only.text and "AAA" not in read_only.text
    assert (await client.get(CSV)).status_code in (401, 403)


def test_an_old_balance_is_written_as_movement_and_an_uncomputable_radar_says_why() -> None:
    week = {
        "week": 1, "start_date": "2026-12-22", "end_date": "2026-12-28", "inflow_cents": 0, "outflow_cents": 30_00,
        "end_balance_cents": 70_00, "inflow_basis": {"known_cents": 0, "estimated_cents": 0, "assumed_cents": 0},
        "outflow_basis": {"known_cents": 0, "estimated_cents": 30_00, "assumed_cents": 0},
        "cheque_inflow_cents": 0, "cheque_outflow_cents": 0,
    }
    radar = {
        **unavailable_radar(date(2026, 12, 22), "x"), "unavailable": None, "weeks": [week],
        "starting_cash_cents": 100_00, "starting_cash_as_of": "2026-09-01",
        "verdict": {"state": "stale", "text": "Ekstre eski."},
    }
    at = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
    row = _table(_lines(radar_csv(radar, at)))[0]
    assert row["Birikmiş hareket"] == "-30.00" and row["Giriş"] == "" and row["Çıkış tahmini"] == "30.00"
    broken = _lines(radar_csv(unavailable_radar(date(2026, 12, 22), "hesaplanamadı: sebep"), at))
    assert ["Not", "hesaplanamadı: sebep"] in broken and not any(r[:1] == ["Hafta"] for r in broken)
