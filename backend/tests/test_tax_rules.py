"""The tax calendar's rules: every rule has its source, and the dates are pinned.

Sources read on 2026-12-14: GİB "Beyanname Verme ve Ödeme Süreleri" table (published
15 Jan 2026), SGK "İşverenlerin Prim Ödeme İşlemleri", VUK md. 18, Law 2429 md. 2,
Diyanet's 2026/2027 religious-day lists. See docs/pilot/vergi-takvimi-kaynaklari.md.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest_asyncio

from app.models.canonical_transaction import CanonicalTransaction
from app.services.tax_calendar import project_tax_obligations, statutory_deadlines
from app.services.tax_rules import (
    RULES,
    RULES_BY_KEY,
    all_scheduled_rules_verified,
    next_working_day,
    official_holidays,
)
from tests.api_helpers import bellek_istemcisi


def _due(kind_key_prefix: str, anchor: date, end: date):
    return {d.key: d for d in statutory_deadlines(anchor, end)}.get(kind_key_prefix)


def test_every_rule_carries_its_source_basis_and_check_date():
    assert len({r.key for r in RULES}) == len(RULES)
    for r in RULES:
        assert r.source_url.startswith("https://"), r.key
        assert r.legal_basis.strip(), r.key
        assert r.checked_on == date(2026, 12, 14), r.key
        assert r.applies_to.strip() and r.period.strip() and r.holiday_shift.strip(), r.key
        if not r.verified:
            assert r.unverified_reason.strip(), f"{r.key}: unverified without a reason"
        if r.verified:
            assert r.declaration_due or r.payment_due, r.key


def test_a_rule_that_generates_dates_is_verified_and_the_others_are_listed_not_scheduled():
    scheduled = [r for r in RULES if r.tax_type]
    assert {r.tax_type for r in scheduled} == {"kdv", "muhtasar", "sgk", "gecici_vergi"}
    assert all(r.verified and r.due_day for r in scheduled)
    assert all_scheduled_rules_verified()
    for key in ("kurumlar_yillik", "gelir_yillik", "ba_bs", "e_defter_berat"):
        assert not RULES_BY_KEY[key].verified and RULES_BY_KEY[key].tax_type is None
    # Nothing unverified ever produces a date.
    kinds = {d.kind for d in statutory_deadlines(date(2026, 1, 1), date(2027, 12, 31))}
    assert kinds <= {r.tax_type for r in scheduled}


def test_muhtasar_is_due_on_the_26th_not_the_28th():
    # Corrected: the module used 28. GİB's table: "izleyen ayın 26 ncı günü".
    d = _due("muh01/2027", date(2027, 1, 1), date(2027, 1, 31))
    assert d is not None and d.due == date(2027, 1, 26)  # a Tuesday
    assert d.verified is True


def test_pinned_dates_for_2026_and_2027():
    d = {x.key: x for x in statutory_deadlines(date(2027, 1, 1), date(2027, 2, 28))}
    assert d["kdv01/2027"].due == date(2027, 1, 28)  # Thursday, KDV of December 2026
    assert d["sgk01/2027"].due == date(2027, 2, 1)  # 31 Jan 2027 is a Sunday
    assert d["gec42026"].due == date(2027, 2, 17)  # Q4 2026, Wednesday
    assert d["gec42026"].verified is True
    assert all(x.verified for x in d.values() if x.key != "kdv02/2027")


def test_the_fourth_provisional_quarter_exists_from_2025_only():
    keys = {d.key for d in statutory_deadlines(date(2026, 2, 1), date(2026, 2, 28))}
    assert "gec42025" in keys and date(2026, 2, 17) == {d.key: d.due for d in statutory_deadlines(date(2026, 2, 1), date(2026, 2, 28))}["gec42025"]
    assert "gec42024" not in {d.key for d in statutory_deadlines(date(2025, 2, 1), date(2025, 2, 28))}


def test_a_sunday_moves_to_monday_and_stays_verified():
    # KDV due 28 June 2026 is a Sunday (VUK md. 18/4: next working day).
    due, shift_ok = next_working_day(date(2026, 6, 28))
    assert (due, shift_ok) == (date(2026, 6, 29), True)
    d = _due("kdv06/2026", date(2026, 6, 1), date(2026, 6, 30))
    assert d is not None and d.due == date(2026, 6, 29) and d.verified


def test_a_deadline_on_an_official_holiday_moves_to_the_next_working_day():
    # 17 May 2027 is the 2nd day of Kurban Bayramı (16-19 May 2027, Diyanet): Thursday 20 May.
    assert date(2027, 5, 17) in official_holidays(2027)
    assert next_working_day(date(2027, 5, 17)) == (date(2027, 5, 20), True)
    d = _due("gec12027", date(2027, 5, 1), date(2027, 5, 31))
    assert d is not None and d.due == date(2027, 5, 20) and d.verified
    # Ramazan Bayramı 2026 (20-22 March, Friday to Sunday): a deadline on the 20th lands on Monday 23rd.
    assert next_working_day(date(2026, 3, 20)) == (date(2026, 3, 23), True)


def test_a_saturday_deadline_still_moves_but_is_not_called_verified():
    # 28 Feb 2026 is a Saturday: the official texts read do not say Saturday is a holiday.
    assert next_working_day(date(2026, 2, 28)) == (date(2026, 3, 2), False)
    d = _due("kdv02/2026", date(2026, 2, 1), date(2026, 3, 31))
    assert d is not None and d.due == date(2026, 3, 2) and d.verified is False


def test_a_year_whose_holidays_are_not_recorded_is_not_called_verified():
    assert official_holidays(2028) == frozenset()
    assert next_working_day(date(2028, 6, 14)) == (date(2028, 6, 14), False)


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _cash(org: str, n: int, cents: int, desc: str):
    return CanonicalTransaction(
        org_id=org, source_type="t", source_record_id=f"{org}-{n}",
        transaction_date=datetime(2025, 12, 28, tzinfo=UTC), amount_cents=cents, currency="TRY",
        direction="expense", category="x", counterparty="GIB", description=desc, confidence=90,
        ledger_status="active", basis="cash",
    )


async def test_a_tax_line_with_no_payment_history_contributes_no_amount(client):
    # The calendar lists deadlines for everyone; the radar takes a tax only if this company paid it.
    async with client._maker() as db:
        assert await project_tax_obligations(db, "no-history", date(2026, 2, 2), 13) == []


async def test_only_a_tax_this_company_paid_becomes_a_line_and_it_names_its_source(client):
    org = "kdv-only"
    async with client._maker() as db:
        db.add(_cash(org, 1, 1_800_000, "VERGI DAIRESI KDV ODEMESI"))
        await db.commit()
        out = await project_tax_obligations(db, org, date(2026, 2, 2), 13)
    assert out and {p.tax_type for p in out} == {"kdv"}
    assert all(p.amount_cents == 1_800_000 for p in out)  # the company's own median, no rate applied
    assert all(p.rule_key == "kdv_aylik" and p.rule_source_url and p.rule_checked_on == "2026-12-14" for p in out)
    assert any(p.due_rules_verified for p in out)
    assert next(p for p in out if p.expected_date == date(2026, 3, 2)).due_rules_verified is False  # Saturday shift
