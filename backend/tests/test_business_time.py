"""The business calendar (app/core/clock.py): Europe/Istanbul days and months, UTC storage.

Türkiye is fixed UTC+3 all year (no DST since 2016), so the boundary instants are the same every month.
"""
from __future__ import annotations

import ast
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from app.core import clock

APP = Path(__file__).resolve().parents[1] / "app"


def at(y, mo, d, h=0, mi=0, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=UTC)


@pytest.mark.parametrize("instant,today,month", [
    (at(2026, 11, 25, 20, 59, 59), date(2026, 11, 25), "2026-11"),   # one second before Turkish midnight
    (at(2026, 11, 25, 21, 0, 0), date(2026, 11, 26), "2026-11"),     # Turkish midnight: UTC still says the 25th
    (at(2026, 11, 30, 20, 59, 59), date(2026, 11, 30), "2026-11"),
    (at(2026, 11, 30, 21, 0, 0), date(2026, 12, 1), "2026-12"),      # the month turns three hours before UTC
    (at(2026, 12, 31, 21, 0, 0), date(2027, 1, 1), "2027-01"),       # year end
    (at(2028, 2, 28, 21, 0, 0), date(2028, 2, 29), "2028-02"),       # leap day
    (at(2026, 7, 15, 21, 0, 0), date(2026, 7, 16), "2026-07"),       # summer: still +3 (no DST)
])
def test_business_today_and_month_follow_istanbul_midnight(instant, today, month):
    with clock.pinned(instant, tick=False):
        assert clock.business_today() == today
        assert clock.business_month() == month


def test_month_start_is_the_istanbul_midnight_as_a_utc_instant():
    with clock.pinned(at(2026, 11, 30, 21, 30), tick=False):
        assert clock.business_month_start() == date(2026, 12, 1)
        assert clock.business_month_start_utc() == at(2026, 11, 30, 21, 0)
    with clock.pinned(at(2026, 11, 30, 20, 59, 59), tick=False):
        assert clock.business_month_start_utc() == at(2026, 10, 31, 21, 0)
    with clock.pinned(at(2026, 7, 10, 12), tick=False):  # no DST: July's offset is June's and January's
        assert clock.business_month_start_utc() == at(2026, 6, 30, 21, 0)


def test_business_offset_never_changes_across_the_year():
    zone = clock.business_tz()
    offsets = {datetime(2026, m, 15, 12, tzinfo=UTC).astimezone(zone).utcoffset() for m in range(1, 13)}
    assert len(offsets) == 1 and next(iter(offsets)).total_seconds() == 3 * 3600


def test_the_zone_is_configurable_and_a_typo_is_not_silently_utc(monkeypatch):
    monkeypatch.setenv("BUSINESS_TIMEZONE", "UTC")
    with clock.pinned(at(2026, 11, 25, 21, 30), tick=False):
        assert clock.business_today() == date(2026, 11, 25)
    monkeypatch.setenv("BUSINESS_TIMEZONE", "Mars/Olympus")
    with pytest.raises(ValueError):
        clock.business_tz()


def test_the_default_falls_back_to_fixed_plus_three_without_a_tz_database(monkeypatch):
    def missing(_name):
        raise clock.ZoneInfoNotFoundError("no tzdata")

    monkeypatch.delenv("BUSINESS_TIMEZONE", raising=False)
    monkeypatch.setattr(clock, "ZoneInfo", missing)
    with clock.pinned(at(2026, 11, 30, 21, 0), tick=False):
        assert clock.business_today() == date(2026, 12, 1)


def test_storage_clock_stays_utc():
    with clock.pinned(at(2026, 11, 30, 21, 30), tick=False):
        assert clock.today() == date(2026, 11, 30)
        assert clock.now().tzinfo is not None and clock.now().utcoffset().total_seconds() == 0


# A business date computed from the UTC clock is exactly the bug this change removed. Each remaining use in
# app/ is a UTC date ON PURPOSE; a new one has to be argued for here.
_UTC_DATE_ALLOWED = {
    ("services/notification_service.py", "strftime('%Y%m%d')"): "outbox dedupe key, never shown",
    ("services/ledger_period.py", "strftime('%Y-%m')"): "already on the Istanbul calendar (`istanbul()`): the ledger's legal month",

}


def _is_now_call(node: ast.AST) -> bool:
    """`datetime.now(...)`, `.utcnow()` or `.today()`: the wall instant, UTC or the machine's zone."""
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"now", "utcnow", "today"}


def _has_now_call(node: ast.AST) -> bool:
    return any(_is_now_call(n) for n in ast.walk(node))


def _utc_date_derivations() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP).as_posix()
        if rel == "core/clock.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                # a bare `date.today()` is the machine's calendar, never the business one
                if node.func.attr == "today" and isinstance(node.func.value, ast.Name) and node.func.value.id == "date":
                    found.add((rel, "date.today()"))
                if _is_now_call(node.func.value):
                    if node.func.attr == "date":
                        found.add((rel, "date()"))
                    elif node.func.attr == "strftime" and node.args and isinstance(node.args[0], ast.Constant):
                        fmt = str(node.args[0].value)
                        if "%Y" in fmt and "%H" not in fmt:  # a date or month ("... UTC" stamps state their zone)
                            found.add((rel, f"strftime({fmt!r})"))
            # `now().year` / `.month` / `.day`: a calendar field of the UTC (or machine-local) instant
            if isinstance(node, ast.Attribute) and node.attr in {"year", "month", "day"} and _has_now_call(node.value):
                found.add((rel, f"now().{node.attr}"))
            # `now().isoformat()[:10]` / `[:7]`: a date or month cut out of an instant's text
            if (
                isinstance(node, ast.Subscript)
                and isinstance(node.slice, ast.Slice)
                and isinstance(node.slice.upper, ast.Constant)
                and node.slice.upper.value in (7, 10)
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute)
                and node.value.func.attr == "isoformat"
                and _has_now_call(node.value.func.value)
            ):
                found.add((rel, f"isoformat()[:{node.slice.upper.value}]"))
    return found


def test_no_business_date_is_derived_from_the_utc_clock():
    unexpected = _utc_date_derivations() - set(_UTC_DATE_ALLOWED)
    assert unexpected == set(), f"derive business dates with clock.business_today()/business_month(): {sorted(unexpected)}"
