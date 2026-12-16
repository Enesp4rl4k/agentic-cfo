"""Small findings of the second observation run: each fix has the words it now says.

The week of a cheque follows the clock (a Friday and a Monday), a tax line names the authority it is owed to, an
amount in the Turkish text is written the Turkish way, the decision snapshot of an action states its currency,
and the host command refuses an address no mail can reach.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.core import clock
from app.core.currency_totals import currency_note
from app.models.open_item import OpenItem
from app.services.briefing_answer import action_currency
from app.services.cek_senet import G_NEXT_30, G_THIS_WEEK, group_of
from app.services.radar_obligations import _tax_item
from app.services.tax_calendar import TaxObligationProjection
from scripts.issue_pilot_invite import address_refusal

FRIDAY = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
MONDAY = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize("instant", [FRIDAY, MONDAY], ids=["friday", "monday"])
def test_a_cheque_a_week_out_is_the_next_period_never_this_week(instant):
    with clock.pinned(instant, tick=False):
        today = clock.business_today()
        in_six_days = OpenItem(due_date=today + timedelta(days=6), status="open")
        in_seven_days = OpenItem(due_date=today + timedelta(days=7), status="open")
        assert group_of(in_six_days, today, False) == G_THIS_WEEK
        assert group_of(in_seven_days, today, False) == G_NEXT_30


def test_the_two_clocks_are_a_friday_and_a_monday():
    assert FRIDAY.weekday() == 4 and MONDAY.weekday() == 0


def _tax(tax_type: str) -> TaxObligationProjection:
    return TaxObligationProjection(
        id=f"t-{tax_type}", tax_type=tax_type, title="x", amount_cents=10_000_00, expected_date=date(2026, 12, 26),
        source_basis="historical_cash_median", observed_payments=2,
    )


@pytest.mark.parametrize("tax_type, who", [("sgk", "SGK"), ("kdv", "GİB"), ("muhtasar", "GİB")])
def test_a_tax_line_names_the_authority_it_is_owed_to(tax_type, who):
    assert _tax_item(_tax(tax_type), {}).counterparty == who


def test_a_foreign_amount_in_a_turkish_sentence_is_written_the_turkish_way():
    note = currency_note("TRY", [{"currency": "USD", "revenue_cents": 17_650_000, "expense_cents": 7_368_200}])
    assert "176.500,00 USD gelir" in note and "73.682,00 USD gider" in note
    assert "176,500.00" not in note


def test_the_action_amount_states_the_currency_of_the_open_items_it_names():
    briefing = SimpleNamespace(action_items=[{"currency": "usd", "amount_cents": 1}, {"currency": "TRY"}])
    assert action_currency(briefing) == "USD"
    assert action_currency(SimpleNamespace(action_items=[])) is None  # none stated: none guessed
    assert action_currency(SimpleNamespace(action_items=[{"currency": " "}, {"amount_cents": 3}])) is None


@pytest.mark.parametrize("email", ["ayse@firma.com.tr", "ayse@ornek-ticaret.com"])
def test_the_host_command_accepts_a_reachable_address(email):
    assert address_refusal(email) is None


@pytest.mark.parametrize("email", ["ayse@firma.test", "ayse@firma.invalid", "ayse", "ayse@"])
def test_the_host_command_refuses_an_address_no_mail_can_reach(email):
    refusal = address_refusal(email)
    assert refusal is not None and refusal.startswith("NOT CREATED")


def test_the_statement_snapshot_carries_the_action_currency():
    import inspect

    from app.services import monday_briefing

    assert '"currency": briefing_answer.action_currency(briefing)' in inspect.getsource(monday_briefing)
