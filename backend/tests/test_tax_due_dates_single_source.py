"""A tax due-day is stated in ONE place: `app.services.tax_rules` (the records) read through `app.services.tax_calendar`.

Two older modules (the e-Fatura calendar, the SMMM tax engine) and the tax agent once carried their own days (KDV on the
26th, geçici vergi "05-17", SGK on the 28th) and disagreed with the verified calendar. This fails when any other module
defines a due day again: as a constant, a `date(y, m, 26)`, a "mm-dd" literal or a sentence ("ayın 26'sı").
Consumers show the dates `tax_calendar` hands them, with each rule's source and verified flag.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
OWNERS = {"services/tax_rules.py", "services/tax_calendar.py"}

_DAY = r"(?:1[0-9]|2[0-9]|3[01])"
PATTERNS: dict[str, re.Pattern[str]] = {
    "a constant that names a due day": re.compile(r"^\s*[A-Z_]*(?:BEYANNAME_GUN|MUHTASAR_GUN|SON_GUN|DUE_DAY|VADE_GUN)\w*\s*=", re.M),
    "a date built on a due day": re.compile(r"\bdate\([^)\n]*,\s*(?:17|26|28)\s*\)"),
    "a month-day literal of a due day": re.compile(r"[\"'](?:0[1-9]|1[0-2])-(?:17|26|28)[\"']"),
    "a formatted ISO date on a due day": re.compile(r"\}-(?:17|26|28)[\"']"),
    "a sentence that gives the day": re.compile(rf"(?:\bay(?:ın|ı|in)|ertesi ay|izleyen ay)\W{{0,3}}\s*(?:ın |nın |nin )?{_DAY}(?:\W|$)", re.I),
    "an ordinal day": re.compile(rf"\b{_DAY}\.\s?(?:gün|gun)", re.I),
    "a due_day field": re.compile(r"\bdue_day\s*[=:]"),
}


def violations(source: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for what, pattern in PATTERNS.items():
        for m in pattern.finditer(source):
            found.append((source.count("\n", 0, m.start()) + 1, what))
    return sorted(found)


def _scan() -> dict[str, list[tuple[int, str]]]:
    out: dict[str, list[tuple[int, str]]] = {}
    for path in APP.rglob("*.py"):
        rel = path.relative_to(APP).as_posix()
        if rel in OWNERS:
            continue
        hits = violations(path.read_text(encoding="utf-8"))
        if hits:
            out[rel] = hits
    return out


def test_no_module_outside_the_calendar_defines_a_tax_due_day() -> None:
    assert _scan() == {}


@pytest.mark.parametrize("source", [
    "KDV_BEYANNAME_GUN = 28",
    "due = date(year, month, 26)",
    'GECICI = {"03": "05-17"}',
    'due = f"{y:04d}-{m:02d}-26"',
    '"KDV: ertesi ayın 28\'i"',
    "# Muhtasar: her ayın 26'sı",
    '"KDV ödemeleri (26. gün) takip edilmekte"',
    "rule = Rule(due_day=26)",
])
def test_the_guard_catches_the_patterns_it_forbids(source: str) -> None:
    assert violations(source), source


@pytest.mark.parametrize("source", [
    "due = date(year, month, 1)",
    'start = "2024-01-31"',
    "next_year = year + 1",
    "since the 5th day of the month",
])
def test_the_guard_leaves_other_dates_alone(source: str) -> None:
    assert not violations(source), source


def test_the_efatura_calendar_reads_the_calendars_dates() -> None:
    from app.services.gib_efatura import compute_tax_calendar
    from app.services.tax_calendar import period_deadline

    inv = [
        {"direction": "outbound", "vat_amount": 200.0, "net_amount": 1000.0},
        {"direction": "inbound", "vat_amount": 50.0, "net_amount": 250.0},
    ]
    for year, month in ((2026, 3), (2026, 12), (2026, 11)):
        out = compute_tax_calendar(inv, f"{year}-{month:02d}")
        kdv = period_deadline("kdv", year, month)
        assert kdv is not None
        assert out["kdv_due"]["due_date"] == kdv.due.isoformat()
        assert out["kdv_due"]["verified"] is kdv.verified
        assert out["kdv_due"]["source_url"] == kdv.rule.source_url
        assert out["payment_calendar"][0]["due_date"] == kdv.due.isoformat()
        assert out["kdv_net"] == 150.0
        assert "beyannameniz farklı olabilir" in out["kdv_basis"].lower()
        # Provisional tax: the deadline is shown, the amount is not computed.
        assert out["gecici_vergi"]["amount"] is None and out["gecici_vergi"]["status"] == "hesaplanmadı"
        assert "estimated_corporate_tax" not in out


def test_kdv_is_due_on_the_28th_not_the_26th() -> None:
    from app.services.tax_calendar import period_deadline

    d = period_deadline("kdv", 2026, 8)  # August period, due in September: the 28th is a Monday
    assert d is not None and d.due == date(2026, 9, 28) and d.verified


def test_the_tax_agent_calendar_reads_the_calendars_dates() -> None:
    from app.agents.tax_agent import _payment_calendar
    from app.services.tax_calendar import period_deadline

    cal = _payment_calendar("2026-03")
    by_type = {p["tax_type"]: p for p in cal}
    assert set(by_type) == {"kdv", "muhtasar", "sgk", "gecici_vergi"}
    for kind, p in by_type.items():
        d = period_deadline(kind, 2026, 3)
        assert d is not None and p["due_date"] == d.due.isoformat() and p["verified"] is d.verified
        assert p["amount"] is None and p["amount_status"] == "hesaplanmadı"
        assert p["source_url"] and p["checked_on"] and p["verification_label"]
    assert "geçici" not in " ".join(p["tax_type"] for p in _payment_calendar("2026-04"))


def test_an_unverified_date_carries_the_label() -> None:
    from app.services.tax_calendar import (
        UNVERIFIED_LABEL,
        VERIFIED_LABEL,
        deadline_record,
        period_deadline,
    )

    # 17 Nov 2026 is a Tuesday: verified. 28 Nov 2026 (KDV for October) is a Saturday: shifted, the shift unverified.
    ok = deadline_record(period_deadline("gecici_vergi", 2026, 9))  # type: ignore[arg-type]
    assert ok["verified"] and ok["verification_label"] == VERIFIED_LABEL
    sat = period_deadline("kdv", 2026, 10)
    assert sat is not None and not sat.verified
    assert deadline_record(sat)["verification_label"] == UNVERIFIED_LABEL == "doğrulanmadı — mali müşavirinize teyit ettirin"
