"""A key with an ambiguous credit word (`kredi`, `credit`, `debit`) AND an explicit identity segment: the identity wins, but only when the VALUE
passes that type's own check. Bare `kredi` / `kredi_no`: a Luhn-valid card only. Amount keys, amounts and dates are never altered.
Every number is invented: TCKN 10000000146 / VKN 7291045386 / card 4111... pass their checks; A passes the VKN checksum by accident."""
from __future__ import annotations

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

TCKN, VKN, CARD, CARD_G, PHONE_G, PHONE_C = "10000000146", "7291045386", "4111111111111111", "4111 1111 1111 1111", "0532 123 45 67", "05321234567"
A = "3744112455"  # an amount that passes the VKN checksum


def _masked(text: str, value: str) -> None:
    out = Pseudonymizer().mask(text)
    assert value not in out and out != text, repr(out)


def _same(text: str) -> None:
    assert Pseudonymizer().mask(text) == text, repr(text)


@pytest.mark.parametrize("text, value", (
    (f'{{"kredi_tckn": "{TCKN}"}}', TCKN), (f'{{"kredi_basvuru_tckn": "{TCKN}"}}', TCKN), (f'{{"kredi_basvuru_tckn": {TCKN}}}', TCKN),
    (f'{{"kredi_tel": "{PHONE_G}"}}', PHONE_G), (f'{{"kredi_tel": "{PHONE_C}"}}', PHONE_C), (f"kredi_telefon: {PHONE_G}", PHONE_G),
    (f'{{"kredi": "{CARD_G}"}}', CARD_G), (f'{{"kredi": "{CARD}"}}', CARD), (f'{{"kredi_no": "{CARD}"}}', CARD),
    (f'{{"kredi_no": "{CARD_G}"}}', CARD_G), (f"kredi-kimlik: {TCKN}", TCKN),
    (f'{{"credit_customer_tckn": "{TCKN}"}}', TCKN), (f'{{"creditTckn": "{TCKN}"}}', TCKN), (f'{{"debit_gsm": "{PHONE_G}"}}', PHONE_G),
    (f'{{"krediVkn": {A}}}', A), (f'{{"kredi_vkn": "{VKN}"}}', VKN), (f'{{"credit_vergi_no": "{VKN}"}}', VKN),
    (f"kredi_basvuru_tckn={TCKN}", TCKN), ('{"kredi_iban": "TR330006100519786457841326"}', "TR330006100519786457841326"),
))
def test_the_identity_segment_of_a_credit_key_wins_when_the_value_passes_its_check(text: str, value: str) -> None:
    _masked(text, value)


@pytest.mark.parametrize("text, value", (
    (f'{{"kredi_tckn": "{TCKN}"}}', TCKN), (f'{{"kredi_tel": "{PHONE_G}"}}', PHONE_G), (f'{{"kredi": "{CARD_G}"}}', CARD_G),
    (f"kredi-kimlik: {TCKN}", TCKN), (f'{{"krediVkn": {A}}}', A),
))
def test_a_masked_credit_key_value_is_restored_byte_exact(text: str, value: str) -> None:
    p = Pseudonymizer()
    masked = p.mask(text)
    assert value not in masked and p.restore(masked) == text


@pytest.mark.parametrize("text", (
    f'{{"kredi_no": "{TCKN}"}}', f'{{"kredi": "{TCKN}"}}', f'{{"kredi_no": {A}}}', f'{{"kredi": "{PHONE_C}"}}', f'{{"kredi": "{VKN}"}}',  # bare key: card only
    '{"kredi_no": "4111111111111112"}', '{"kredi": "1234567890123456"}',                                                          # Luhn fails
    '{"kredi_tckn": "15000000000"}', '{"kredi_tckn": "1500000"}', '{"kredi_tckn": 10000000000}',                                  # TCKN checksum fails
    '{"kredi_vkn": "1500000000"}', '{"kredi_tel": "1500000"}', '{"kredi_tel": "15000"}', '{"kredi_tel": 1500000000}',             # VKN / phone shape fails
    '{"kredi_tckn": "15000000000 TL"}',
))
def test_a_value_that_fails_the_check_of_a_credit_key_stays_untouched(text: str) -> None:
    _same(text)


@pytest.mark.parametrize("key", (
    "kredi_tutari", "kredi_tutarı", "krediTutari", "krediLimiti", "kredi_limiti", "credit_amount", "creditAmount", "debit_total", "debitTotal",
    "kredi_faiz_orani", "kredi_bakiyesi", "credit_balance", "kredi_borcu", "kredi_tckn_tutari", "kredi_tel_faturasi", "kredi_tckn_limiti",
    "credit_total_tel", "debit_amount_tckn", "kredi_vkn_bakiye", "kredi_kdv", "kredi_odeme", "kredi_taksiti", "kredi_faizi",
))
@pytest.mark.parametrize("value", (TCKN, VKN, A, PHONE_C, PHONE_G, CARD, CARD_G, "1.234.567,89", "1,234,567.89", "12.03.2026", "2026-03-12", "20260312", "41176993.01"))
def test_an_amount_key_with_a_credit_word_never_alters_its_value(key: str, value: str) -> None:
    _same(f'{{"{key}": "{value}"}}')
    _same(f'{{"{key}": {value}}}')
    _same(f"{key}: {value}")
    _same(f"{key}={value}")


@pytest.mark.parametrize("key", ("kredi", "kredi_no", "kredi_tckn", "kredi_tel", "credit_customer_tckn", "kredi-kimlik", "krediVkn", "debit"))
@pytest.mark.parametrize("value", ("1.234.567,89", "1,234,567.89", "1 234 567,89", "12.03.2026", "2026-03-12", "20260312", "12032026", "41176993.01",
                                   "1500", "-1500,25", "120.01.001", "14:05", "1.500.000"))
def test_an_amount_or_a_date_under_a_credit_identity_key_is_never_masked(key: str, value: str) -> None:
    _same(f'{{"{key}": "{value}"}}')
    _same(f'{{"{key}": {value}}}')
    _same(f"{key}: {value}")
    _same(f"{key}={value}")


def test_the_credit_key_rule_does_not_leak_into_the_old_amount_cases() -> None:
    for text in ('{"amount": "10000000146"}', '{"tutar": 10000000146}', "toplam_borc=10000000146", '{"vkn_kredi_limiti": 3744112455}',
                 "Net 10000000146 TL", f'{{"telefon_faturasi": "{PHONE_C}"}}', f'{{"kart_limiti": "{CARD}"}}'):
        _same(text)
    _masked('{"credit_card_number": "4111111111111111"}', CARD)
    _masked('{"kredi_karti_no": "4111111111111111"}', CARD)


LUHN16, LUHN13, NEG = "4111111111111111", "4739143744380", "-4739143744380"


@pytest.mark.parametrize("key", ("kredi_tckn", "debit_kimlik_no", "kredi-kimlik", "credit_customer_tckn", "kredi_vkn", "kredi_vergi_no", "kredi_tel", "debit_gsm",
                                 "kredi_basvuru_tc", "krediTelefon"))
@pytest.mark.parametrize("value", (LUHN16, LUHN13, "4111 1111 1111 1111"))
def test_a_luhn_number_fails_the_check_of_a_non_card_segment_and_stays_untouched(key: str, value: str) -> None:
    _same(f'{{"{key}": "{value}"}}')
    _same(f"{key}: {value}")
    _same(f'{{"{key}": {value}}}' if " " not in value else f"{key}={value}")


@pytest.mark.parametrize("key", ("kredi_tckn", "kredi_tel", "kredi_vkn", "kredi", "kredi_no", "debit_kimlik_no"))
@pytest.mark.parametrize("value", (NEG, f"-{TCKN}", f"-{VKN}", f"+{PHONE_C}", f"-{CARD}", "−" + TCKN))
def test_a_signed_number_under_a_credit_key_is_never_masked(key: str, value: str) -> None:
    _same(f'{{"{key}": "{value}"}}')
    _same(f'{{"{key}": {value}}}')
    _same(f"{key}: {value}")


@pytest.mark.parametrize("key", (
    "kredi_vergi_noksani", "kredi_vergi_nominal", "kredi_vergi_nokta", "kredi_telafi", "kredi_tcmb_kuru", "kredi_telekom", "kredi_ibanez", "kredi_telef",
    "kredi_vkntl", "kredi_kimlikli", "kredi_tcx", "kredi_kartal", "kredi_cardio", "kredi_gsmx", "kredi_vergi", "kredi_vergi_nosu",
))
@pytest.mark.parametrize("value", (TCKN, VKN, A, PHONE_C, PHONE_G, CARD, CARD_G, LUHN13))
def test_a_word_that_merely_contains_a_segment_is_not_an_identity_segment(key: str, value: str) -> None:
    _same(f'{{"{key}": "{value}"}}')
    _same(f'{{"{key}": {value}}}' if " " not in value else f"{key}: {value}")
    _same(f"{key}: {value}")


@pytest.mark.parametrize("text, value", (
    (f'{{"kredi_vergino": "{VKN}"}}', VKN), (f'{{"kredi_vergi_numarasi": "{VKN}"}}', VKN), (f'{{"krediVergiNo": "{VKN}"}}', VKN),
    (f'{{"kredi_tc_kimlik_no": "{TCKN}"}}', TCKN), (f'{{"kredi_kart": "{CARD}"}}', CARD), (f'{{"debit_card": "{CARD}"}}', CARD),
))
def test_whole_segments_across_word_boundaries_are_matched(text: str, value: str) -> None:
    _masked(text, value)


@pytest.mark.parametrize("key", ("kredi_tel", "debit_gsm", "kredi_tckn", "kredi", "kredi_no"))
@pytest.mark.parametrize("value", ("4 576 821 276 420", "4.576.821.276", "5 321 234 567", "10.000.000.146", "4,739,143,744,380", "4'576'821'276"))
def test_a_thousands_grouped_number_under_a_credit_key_is_never_masked(key: str, value: str) -> None:
    _same(f'{{"{key}": "{value}"}}')
    _same(f"{key}: {value}")
