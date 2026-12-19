"""Pilot rehearsal 7, findings 7 and 9 (small ones): the preview's date fact and the radar read that survives a busy file."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.exc import OperationalError

from app.api.veri_onizleme import _uyarilar, ileri_tarihli
from tests.api_helpers import kullanici


def test_the_preview_states_how_many_rows_are_dated_after_today_and_blocks_nothing():
    rows = [{"transaction_date": "2026-12-18"}, {"transaction_date": "2026-12-30"}, {"transaction_date": "2026-12-25T00:00:00"}, {}]
    assert ileri_tarihli(rows, date(2026, 12, 19)) == {"adet": 2, "son": "2026-12-30"}
    assert ileri_tarihli(rows, date(2026, 12, 30)) == {"adet": 0, "son": None}      # today itself is not ahead
    assert ileri_tarihli([], date(2026, 12, 19)) == {"adet": 0, "son": None}


def test_the_warning_carries_the_count_and_the_latest_day():
    p = {"para": {"belirtilmemis_satir": 0}, "mutabakat": [], "bekleyen": {"sorunlar": []},
         "sayilar": {"olasi_mukerrer": 0, "hesaplanamayan": 0, "tekrar": 0, "kabul": 5, "bekleyen": 0, "ileri_tarihli": 2},
         "sutun_kararlari": [], "hesap": {"bilinen": True, "ipucu": None}, "tarih_araligi": {"ilk": "2026-12-01", "son": "2026-12-30"}}

    class _H:
        mt940 = None
        tablolar = 1
    found = [u for u in _uyarilar(p, _H(), {}) if u["kod"] == "ileri_tarihli"]
    assert found == [{"kod": "ileri_tarihli", "params": {"adet": 2, "son": "2026-12-30"}}]


@pytest.mark.asyncio
async def test_the_cash_radar_is_served_when_its_forecast_record_cannot_be_written(client, monkeypatch):
    """The GET used to answer 503 when SQLite refused the write of today's forecast record while the worker held the file."""
    import app.services.radar_forecast_log as log

    async def busy(*_a, **_k):
        raise OperationalError("INSERT", {}, Exception("database is locked"))

    monkeypatch.setattr(log, "knows_something", lambda _r: True)
    monkeypatch.setattr(log, "record_forecast", busy)
    headers, _org, _uid = await kullanici(client, "radar-mesgul@x.com")
    res = await client.get("/api/v1/ledger/cash-radar", headers=headers)
    assert res.status_code == 200, res.text
