"""A wrapped description line attaches to the row above it; the NEXT account's title line does not.

Found by the end-to-end test of the bulk currency choice: in a text PDF with two accounts the second block's title ("IBAN: TR...")
was appended to the last row of the first block ("Maaş ödemesi IBAN: ..."). A text with one account (or none) is read exactly as before.
"""
from __future__ import annotations

from app.parsers.banks.garanti import GarantiParser
from tests.test_text_lines_invariant import _pipeline

IBAN_1 = "IBAN: TR330006100519786457841326"
IBAN_2 = "IBAN: TR320010009999901234567890"
HEAD = "GARANTİ BBVA Hesap Ekstresi\nTarih Valör Açıklama Tutar Bakiye\n"
ROWS_1 = "01.01.2026 01.01.2026 Maaş ödemesi +2.000,00 12.000,00\n02.01.2026 02.01.2026 Kira -1.000,00 11.000,00\n"
ROWS_2 = "03.01.2026 03.01.2026 Export +500,00 500,00\n"


def _descriptions(text: str) -> list[str]:
    rows, _ = _pipeline(GarantiParser, text)
    return [str(r["description"]) for r in rows]


def test_a_normal_continuation_line_still_attaches_to_its_row() -> None:
    text = HEAD + ROWS_1 + "ACME LTD FATURA ÖDEMESİ\n" + ROWS_2
    assert any(d.endswith("Kira ACME LTD FATURA ÖDEMESİ") for d in _descriptions(text))


def test_the_next_accounts_title_is_not_glued_to_the_previous_row() -> None:
    text = HEAD + IBAN_1 + "\n" + ROWS_1 + IBAN_2 + "\n" + ROWS_2
    descriptions = _descriptions(text)
    assert descriptions and not any("IBAN" in d or "TR33" in d or "TR32" in d for d in descriptions), descriptions


def test_a_currency_title_between_accounts_is_not_glued_either() -> None:
    text = HEAD + "TL Hesabı\n" + ROWS_1 + "Dolar Hesabı\n" + ROWS_2
    descriptions = _descriptions(text)
    assert "Kira" in descriptions and "Maaş ödemesi" in descriptions, descriptions     # no title text on either row


def test_a_single_account_file_is_read_as_before_even_if_a_wrapped_line_mentions_an_iban() -> None:
    text = HEAD + ROWS_1 + IBAN_2 + "\n" + ROWS_2
    assert any(d.endswith(f"Kira {IBAN_2}") for d in _descriptions(text))
