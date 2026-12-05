"""PR #173 sixth review: three regressions versus master, pinned. Every input is invented; A passes the VKN checksum and B the TCKN
checksum on purpose (amounts), V is an invented VKN."""
from __future__ import annotations

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

A, B, V, T = "3744112455", "13797895964", "7291045386", "5321234567"
N, M = "1500000000", "1500000"  # fail the VKN checksum / the phone shape


def _same(text: str) -> None:
    assert Pseudonymizer().mask(text) == text, repr(text)


@pytest.mark.parametrize("text", (
    f'{{"vkn_kredi": {N}}}', f'{{"krediVkn": {N}}}', f'{{"tel_kredi": {N}}}', f'{{"kredi_tutari": {A}}}', f'{{"vkn_kredi_limiti": {A}}}',
    f"vkn_kredi: {N}", f"tel_kredi={M}",
))
def test_a_key_with_kredi_is_an_amount_like_credit(text: str) -> None:
    # PR "kredi anahtari": with an explicit identity segment the key is an amount only while the value fails that type's check (N, M do;
    # A passes the VKN checksum, so `{"krediVkn": A}` is now masked: test_llm_egress_credit_keys.py).
    _same(text)


@pytest.mark.parametrize("text, value", (
    ('{"kredi_karti_no": "4111111111111111"}', "4111111111111111"), ('{"kredi_karti": "4111111111111111"}', "4111111111111111"),
    ('{"krediKarti": "4111111111111111"}', "4111111111111111"), ('{"credit_card": "4111111111111111"}', "4111111111111111"),
    (f'{{"vkn": {V}}}', V),
))
def test_card_and_identifier_keys_stay_masked(text: str, value: str) -> None:
    assert value not in Pseudonymizer().mask(text), text


@pytest.mark.parametrize("blank", ("\n", "\n \n", "\n\t\n", "\n\n\n", "\r\n\r\n"))
@pytest.mark.parametrize("header", ("Satış", "Avans"))
@pytest.mark.parametrize("last", ("Tutar", "KDV"))
@pytest.mark.parametrize("delimiter", (";", "|"))
def test_a_blank_line_between_a_non_identity_header_and_its_row_changes_nothing(blank: str, header: str, last: str, delimiter: str) -> None:
    _same(f"{header}{delimiter}{last}{blank}{B}{delimiter}1500")
    _same(f"Firma{delimiter}{header}{delimiter}{last}{blank}ACME{delimiter}{B}{delimiter}1500")


@pytest.mark.parametrize("text", (
    f"Ödeme, VKN, Tutar\n\n{B}, 12.500,00 TL", f"Tarih, Tutar\n{B} Tutar: 12.500,00", f"Satış, Tutar\n{B} Tutar: 12.500,00",
))
def test_comma_variants_change_nothing(text: str) -> None:
    _same(text)


def test_an_identity_column_is_still_masked_with_or_without_a_blank_line() -> None:
    assert V not in Pseudonymizer().mask(f"Firma;VKN\nACME;{V}")
    # master leaves the blank-line form unchanged; the table is now recognised across the blank line and its VKN column is masked
    assert V not in Pseudonymizer().mask(f"Firma;VKN\n\nACME;{V}")
