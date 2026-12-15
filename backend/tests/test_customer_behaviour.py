"""How a customer has paid: counted facts over 12 months, with the sample size always said and a minimum before any figure."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services.customer_behaviour import MIN_CLOSED, ClosedItem, in_period, measure, period_start

TODAY = date(2026, 12, 15)


def _c(n: int, due: date | None, paid: date | None) -> ClosedItem:
    return ClosedItem(id=f"c{n}", due_date=due, paid_on=paid)


def test_the_period_is_the_same_day_twelve_months_back():
    assert period_start(TODAY) == date(2025, 12, 15)
    assert period_start(date(2028, 2, 29)) == date(2027, 2, 28)   # no 29 February the year before: the 28th
    assert period_start(date(2026, 1, 31), 11) == date(2025, 2, 28)


def test_the_payment_day_boundary_is_inclusive_on_both_ends():
    assert in_period(date(2025, 12, 15), TODAY) and in_period(TODAY, TODAY)
    assert not in_period(date(2025, 12, 14), TODAY) and not in_period(date(2026, 12, 16), TODAY)
    assert not in_period(None, TODAY)


def test_a_payment_on_the_due_day_is_on_time_and_one_day_after_is_late():
    items = [_c(1, date(2026, 10, 1), date(2026, 9, 30)), _c(2, date(2026, 10, 1), date(2026, 10, 1)), _c(3, date(2026, 10, 1), date(2026, 10, 2))]
    out = measure(items, TODAY)
    assert (out["enough"], out["on_time"], out["late"], out["median_delay_days"], out["longest_delay_days"]) == (True, 2, 1, 1, 1)


def test_exactly_the_minimum_gives_figures_and_one_less_gives_none():
    base = [_c(i, date(2026, 10, 1), date(2026, 10, 11)) for i in range(MIN_CLOSED)]
    enough = measure(base, TODAY)
    assert enough["enough"] and enough["measured"] == MIN_CLOSED and enough["late"] == MIN_CLOSED and enough["median_delay_days"] == 10
    few = measure(base[:-1], TODAY)
    assert not few["enough"] and few["measured"] == MIN_CLOSED - 1
    assert (few["on_time"], few["late"], few["median_delay_days"], few["longest_delay_days"]) == (None, None, None, None)


def test_the_median_of_an_even_count_can_be_a_half_day_and_the_longest_is_the_maximum():
    items = [_c(i, date(2026, 10, 1), date(2026, 10, 1) + timedelta(days=d)) for i, d in enumerate([2, 3, 5, 40])]
    out = measure(items, TODAY)
    assert out["late"] == 4 and out["median_delay_days"] == 4 and out["longest_delay_days"] == 40
    odd = measure([_c(i, date(2026, 10, 1), date(2026, 10, 1) + timedelta(days=d)) for i, d in enumerate([1, 2, 4, 5])], TODAY)
    assert odd["median_delay_days"] == 3


def test_nobody_late_gives_no_median_not_zero():
    items = [_c(i, date(2026, 10, 10), date(2026, 10, 5)) for i in range(4)]
    out = measure(items, TODAY)
    assert (out["on_time"], out["late"], out["median_delay_days"], out["longest_delay_days"]) == (4, 0, None, None)


def test_only_payments_inside_the_period_count_and_the_rest_are_not_counted_anywhere():
    items = [
        _c(1, date(2025, 11, 1), date(2025, 12, 14)),     # one day before the period starts
        _c(2, date(2025, 11, 1), date(2025, 12, 15)),     # first day of the period
        _c(3, date(2026, 11, 1), date(2026, 12, 15)),     # today
        _c(4, date(2026, 11, 1), date(2026, 11, 20)),
    ]
    out = measure(items, TODAY)
    assert out["closed_in_period"] == 3 and out["measured"] == 3 and out["enough"]
    assert (out["period_start"], out["period_end"], out["months"]) == ("2025-12-15", "2026-12-15", 12)


def test_a_missing_due_day_or_missing_payment_day_enters_no_figure_and_is_counted_apart():
    items = [
        _c(1, None, date(2026, 10, 1)),                    # closed, no due date: in the period, not measurable
        _c(2, date(2026, 9, 1), None),                     # closed, no confirmed match: payment day unknown
        _c(3, date(2026, 9, 1), date(2026, 9, 5)),
    ]
    out = measure(items, TODAY)
    assert out["closed_in_period"] == 2 and out["measured"] == 1 and out["not_measured_no_due_date"] == 1
    assert out["closed_without_match"] == 1 and not out["enough"]


def test_no_closed_item_at_all_is_an_empty_sample_not_an_error():
    out = measure([], TODAY)
    assert (out["closed_in_period"], out["measured"], out["enough"], out["late"]) == (0, 0, False, None)


@pytest.mark.parametrize("today", [date(2026, 12, 31), date(2027, 1, 1), date(2028, 2, 29)])
def test_the_period_follows_the_calendar_at_year_and_leap_boundaries(today):
    start = period_start(today)
    assert start < today and (today - start).days in (365, 366)
