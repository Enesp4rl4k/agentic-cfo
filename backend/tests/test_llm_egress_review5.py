"""PR #173 fifth review: four regressions versus master, pinned. Every input is invented; A passes the VKN checksum and B the TCKN
checksum on purpose (amounts), V is an invented VKN."""
from __future__ import annotations

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

A, B, V, T = "3744112455", "13797895964", "7291045386", "5321234567"
N, M = "1500000000", "1500000"  # fail the VKN checksum / the phone shape


def _same(text: str) -> None:
    assert Pseudonymizer().mask(text) == text, repr(text)


TAX_JOINED = (
    "Vergi Dairesi/VKN/TCKN: {n}", "Vergi Dairesi-VKN / {n}", "Vergi Dairesi ve VKN / {n}", "VD/VKN/TCKN {n}",
    "Vergi Dairesi / VKN-TCKN: {n}", "Vergi Dairesi ve VKN / {n}", "V.D. ve VKN / {n}", "Vergi D. - VKN / {n}",
    "VD ve VKN/TCKN: {n}", "vergi dairesi/vkn/tckn: {n}", "VERGİ DAİRESİ / VKN / {n}", "Vergi Dairesi veya TCKN / {n}",
)


@pytest.mark.parametrize("shape", TAX_JOINED)
@pytest.mark.parametrize("amount", (A, B + " TL"))  # an 11-digit TCKN-valid amount is left alone on master only with its currency
def test_a_label_joined_to_a_tax_office_word_takes_masters_path(shape: str, amount: str) -> None:
    if amount != A and "TCKN" in shape.upper() and shape != "Vergi Dairesi veya TCKN / {n}":
        pytest.skip("a TCKN label directly before a TCKN-valid number masks it on master too")
    _same(shape.format(n=amount))
    _same("Ödeme kaydı; " + shape.format(n=amount) + " ile eşleşti.")


@pytest.mark.parametrize("text", (f"Vergi Dairesi, VKN\n{V} Tutar: 12.500,00", f"Firma, VKN\n{V} Tutar: 12.500,00",
                                  f"Firma, VKN\n{V}", f"Firma, VKN\r\n{V} Tutar: 12.500,00"))
def test_a_comma_line_of_labels_that_is_not_a_table_header_labels_the_next_line_as_on_master(text: str) -> None:
    assert V not in Pseudonymizer().mask(text), repr(text)


@pytest.mark.parametrize("header", ("Satış", "Avans", "Hakediş", "Prim", "Sermaye", "Kasa"))
@pytest.mark.parametrize("last", ("Tutar", "KDV", "Toplam", "Bakiye"))
@pytest.mark.parametrize("delimiter", (";", "|", "\t", ","))
def test_an_11_digit_amount_in_the_first_cell_under_a_non_identity_header_is_never_masked(header: str, last: str, delimiter: str) -> None:
    _same(f"{header}{delimiter}{last}\n{B}{delimiter}1500")
    _same(f"{header}{delimiter}{last}\r\n{B}{delimiter}8287851133")
    _same(f"Firma{delimiter}{header}{delimiter}{last}\nACME{delimiter}{B}{delimiter}1500")


@pytest.mark.parametrize("text", (
    f'{{"vknDebit": {N}}}', f"vkn_credit: {N}", f"tel_debit={M}", f"vkn-debit: {N}", f'{{"telCredit": "{M}"}}',
))
def test_a_key_with_credit_or_debit_is_an_amount(text: str) -> None:
    # PR "kredi anahtari" narrowed this: an explicit identity segment wins when the value ALSO passes its check (A: VKN checksum, T: phone
    # shape; see test_llm_egress_credit_keys.py). N / M fail those checks, so they stay amounts.
    _same(text)


@pytest.mark.parametrize("text, value", (
    ('{"credit_card_number": "4111111111111111"}', "4111111111111111"), ('{"debitCard": "4111111111111111"}', "4111111111111111"),
    ('{"credit_card": "4111111111111111"}', "4111111111111111"), ('{"kredi_karti": "4111111111111111"}', "4111111111111111"),
    ('{"debit_kart_no": "4111111111111111"}', "4111111111111111"),
))
def test_credit_card_and_debit_card_keys_stay_identifiers(text: str, value: str) -> None:
    assert value not in Pseudonymizer().mask(text), text


def test_a_letters_only_row_ends_the_table() -> None:
    text = f"Firma;VKN\nACME;{V}\nTarih;Açıklama\n05.03.2024;{A}"
    masked = Pseudonymizer().mask(text)
    assert V not in masked
    assert A in masked and "05.03.2024" in masked
