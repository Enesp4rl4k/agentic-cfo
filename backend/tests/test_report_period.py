"""The P&L page's result is stored, so it is told what it covers instead of being asked for a period.

`GET /dashboard/{job_id}` stamps `covered_period` (read time, like `provenance`): the months the
stored rows fall in, how many of them hold a row, whether the last is still running. It never
offers a selector (`selectable` is False) and never fills a month the rows do not touch.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.config import get_settings
from app.services.report_period import covered_period
from tests.api_helpers import bellek_istemcisi
from tests.golden_seed import _auth, _guest, _seed_golden


def _series(*months):
    return {"cashflow": {"monthly_series": [{"month": m, "in": 1, "out": 0, "net": 1} for m in months]}}


def test_a_file_result_covers_the_first_to_the_last_month_of_its_rows():
    got = covered_period(_series("2026-01", "2026-02", "2026-03"), today_month="2026-06")
    assert got == {
        "start": "2026-01", "end": "2026-03", "months_with_data": 3, "months_no_movement": 0, "span_months": 3,
        "source": "file", "incomplete": False, "selectable": False,
    }


def test_a_month_without_rows_inside_the_range_is_missing_not_zero():
    # absent from the series: nothing proves it, so it is neither a record month nor a proven-empty one
    got = covered_period(_series("2025-12", "2026-02"), today_month="2026-06")
    assert (got["start"], got["end"]) == ("2025-12", "2026-02")
    assert got["months_with_data"] == 2 and got["months_no_movement"] == 0 and got["span_months"] == 3


def _annotated(*rows):
    """What `annotate_series` hands over for a statement covering Jan-Apr 2026 with rows only in Jan and Apr."""
    from app.services.coverage import annotate_series

    series = [{"month": m, "in": a, "out": b, "net": a - b} for m, a, b in rows]
    extents = [{"start": "2026-01-01", "end": "2026-04-30", "name": "ekstre"}]
    return {"cashflow": {"monthly_series": annotate_series(series, [], extents, today=date(2026, 8, 1))}}


def test_months_a_statement_proves_empty_are_not_counted_as_months_with_records():
    data = _annotated(("2026-01", 500, 0), ("2026-04", 0, 300))
    months = {m["month"]: m for m in data["cashflow"]["monthly_series"]}
    assert months["2026-02"]["in"] == 0 and months["2026-02"]["out"] == 0   # synthesised by annotate_series
    got = covered_period(data, today_month="2026-08")
    assert (got["months_with_data"], got["months_no_movement"], got["span_months"]) == (2, 2, 4)


def test_a_month_outside_the_statement_stays_missing_beside_proven_empty_ones():
    data = _annotated(("2026-01", 500, 0), ("2026-04", 0, 300))
    data["cashflow"]["monthly_series"].append({"month": "2026-06", "in": 1, "out": 0, "net": 1})
    got = covered_period(data, today_month="2026-08")
    assert (got["months_with_data"], got["months_no_movement"], got["span_months"]) == (3, 2, 6)   # May: unproven


def test_the_current_month_is_to_date_and_the_month_before_it_is_not():
    assert covered_period(_series("2026-05", "2026-06"), today_month="2026-06")["incomplete"] is True
    assert covered_period(_series("2026-05"), today_month="2026-06")["incomplete"] is False
    # The first and the last month of a range are inside it.
    assert covered_period(_series("2026-06"), today_month="2026-06")["incomplete"] is True
    assert covered_period(_series("2026-06", "2026-09"), today_month="2026-06")["incomplete"] is True


def test_rows_all_after_the_current_month_are_not_to_date():
    assert covered_period(_series("2026-08"), today_month="2026-06")["incomplete"] is False


def test_a_year_boundary_counts_twelve_apart_months():
    got = covered_period(_series("2025-01", "2025-12", "2026-01"), today_month="2026-06")
    assert got["span_months"] == 13 and got["months_with_data"] == 3


@pytest.mark.parametrize("data", [
    {}, {"cashflow": None}, {"cashflow": {}}, {"cashflow": {"monthly_series": []}},
    _series("2026-13", "garbage", "", "2026-1"),            # nothing that is a month
    {"cashflow": {"monthly_series": ["2026-01", None, 3]}},  # not rows at all
])
def test_a_result_with_no_dated_rows_does_not_know_its_period(data):
    got = covered_period(data, today_month="2026-06")
    assert got["start"] is None and got["end"] is None and got["source"] is None
    assert got["months_with_data"] == 0 and got["span_months"] == 0 and got["incomplete"] is False


def test_malformed_months_are_ignored_but_good_ones_still_count():
    got = covered_period(_series("2026-02", "2026-00", "x", "2026-03"), today_month="2026-06")
    assert (got["start"], got["end"], got["months_with_data"]) == ("2026-02", "2026-03", 2)


def test_a_ledger_result_carries_the_period_it_was_read_for():
    data = {**_series("2020-01"), "source": "ledger",
            "period": {"start": "2025-07", "end": "2026-06", "months": 11}}
    got = covered_period(data, today_month="2026-06")
    assert got == {
        "start": "2025-07", "end": "2026-06", "months_with_data": 11, "months_no_movement": 0, "span_months": 12,
        "source": "ledger", "incomplete": True, "selectable": False,
    }


def test_a_ledger_result_with_no_readable_period_falls_back_to_its_rows():
    data = {**_series("2026-02"), "source": "ledger", "period": {"start": None, "end": None}}
    assert covered_period(data, today_month="2026-06")["source"] == "file"


@pytest.mark.asyncio
async def test_the_dashboard_endpoint_stamps_the_covered_period(monkeypatch):
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    async with bellek_istemcisi() as client:
        await _seed_golden(client._test_sessionmaker)
        data = await _guest(client)
        ctx = await client.get("/api/v1/context/me", headers=_auth(data))
        job_id = ctx.json()["data"]["active_cfo_job_id"]
        res = await client.get(f"/api/v1/dashboard/{job_id}", headers=_auth(data))
    assert res.status_code == 200, res.text
    body = res.json()["data"]
    cp = body["covered_period"]
    assert cp["selectable"] is False
    assert set(cp) == {"start", "end", "months_with_data", "months_no_movement", "span_months", "source", "incomplete", "selectable"}
    series = [m["month"] for m in (body.get("cashflow") or {}).get("monthly_series") or []]
    if series:
        assert (cp["start"], cp["end"]) == (min(series), max(series))
    else:
        assert cp["start"] is None
    assert "provenance" in body   # the stamp sits beside the existing read-time stamp


@pytest.mark.asyncio
async def test_the_dashboard_endpoint_tells_the_months_of_a_stored_result(monkeypatch):
    from sqlalchemy import select

    from app.models.report import Report

    monkeypatch.setattr(get_settings(), "demo_mode", True)
    async with bellek_istemcisi() as client:
        await _seed_golden(client._test_sessionmaker)
        data = await _guest(client)
        ctx = await client.get("/api/v1/context/me", headers=_auth(data))
        job_id = ctx.json()["data"]["active_cfo_job_id"]
        async with client._test_sessionmaker() as db:
            report = (await db.execute(select(Report).where(Report.job_id == job_id))).scalars().one()
            report.data = {**report.data, "cashflow": {"monthly_series": [
                {"month": "2020-01", "in": 1, "out": 0, "net": 1},
                {"month": "2020-03", "in": 1, "out": 0, "net": 1},
            ]}}
            await db.commit()
        res = await client.get(f"/api/v1/dashboard/{job_id}", headers=_auth(data))
    assert res.status_code == 200, res.text
    assert res.json()["data"]["covered_period"] == {
        "start": "2020-01", "end": "2020-03", "months_with_data": 2, "months_no_movement": 0, "span_months": 3,
        "source": "file", "incomplete": False, "selectable": False,
    }
