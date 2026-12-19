"""Prova 10, dil: Pazartesi cümleleri söz/tavsiye vermez; vergi girilmemişken 'vergi görünmüyor' rahatlatmaz."""
from __future__ import annotations

from app.services.monday_sentences import _generate_deterministic_sentences

BASE = {
    "net_change_cents": 0, "end_balance_cents": 610_490_35, "starting_cash_cents": 610_490_35, "approaching_title": "",
    "approaching_amount_cents": 0, "approaching_date": None, "action_title": "", "action_detail": "", "action_amount_cents": 0,
}


def test_no_tax_payment_shown_is_not_called_reassuring_while_no_tax_was_entered():
    for missing in (["tax"], ["rent", "payroll", "tax"], None):
        _, s2, _ = _generate_deterministic_sentences(**BASE, missing_essentials=missing)
        assert s2 == "Radarda bu hafta vadesi gelen bir ödeme görünmüyor; vergi girilmedi."


def test_the_tax_sentence_is_the_plain_one_only_when_tax_was_entered():
    _, s2, _ = _generate_deterministic_sentences(**BASE, missing_essentials=["rent"])
    assert "vergi girilmedi" not in s2 and s2.startswith("Radarda bu hafta vadesi gelen")


def test_the_quiet_week_sentences_promise_nothing_and_advise_nothing():
    s1, _, s3 = _generate_deterministic_sentences(**BASE, missing_essentials=[])
    assert "beklenmemektedir" not in s1 and "gerekmiyor" not in s3
    assert s3.startswith("Radardaki kalemlerle bu hafta nakit açığı görünmüyor")
