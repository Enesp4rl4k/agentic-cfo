"""PR #173 second review: the tax-office label must not reach past its own line or past a second `label:`.

An amount that follows a field label of the NEXT line (or a second label on the same line) is an amount, never the
office's VKN. Every input here is invented and must come back byte for byte; the identifier forms must still be masked."""
from __future__ import annotations

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

AMOUNT = "3744112455"  # passes the VKN checksum on purpose
VKN_ = "7291045386"
FIELDS = ("Avans", "Banka", "Ceza", "Damga", "Faiz", "Harç", "Hasılat", "Kasa", "Kasa Mevcudu", "Ocak", "Mart", "Prim", "SGK",
          "Satış", "Sermaye")
OFFICE_LINES = ("Vergi Dairesi: Kadıköy", "VD: Kadıköy", "V.D.: Kadıköy", "Unvan: ACME Ltd\nVergi Dairesi: Kadıköy")
LINE_BREAKS = ("\n", "\n\n", "\r\n", "\r\n\r\n")
AFTER_FIELD = (": ", ":\t", ":", " - ", " / ")


def _same(text: str) -> None:
    assert Pseudonymizer().mask(text) == text, repr(text)


@pytest.mark.parametrize("field", FIELDS)
def test_a_field_label_on_the_next_line_never_makes_its_amount_a_vkn(field: str) -> None:
    for office in OFFICE_LINES:
        for brk in LINE_BREAKS:
            for sep in AFTER_FIELD:
                _same(f"{office}{brk}{field}{sep}{AMOUNT}")
    _same(f"Vergi Dairesi:\tKadıköy\n{field}: {AMOUNT}\nŞubat: 8287851133")


@pytest.mark.parametrize("field", FIELDS)
def test_a_second_label_on_the_same_line_ends_the_tax_offices_reach(field: str) -> None:
    for head in ("Vergi Dairesi: Kadıköy", "VD: Kadıköy", "V.D.: Kadıköy", "Vergi Dairesi:"):
        _same(f"{head} {field}: {AMOUNT}")
        _same(f"{head} {field}:\t{AMOUNT}")


@pytest.mark.parametrize("text", (
    f"V.D.: Kadıköy : {VKN_}", f"Vergi Dairesi: Kadıköy / {VKN_}", f"V.D.: Büyük Mükellefler - {VKN_}",
    f"Vergi Dairesi / No: Kadıköy / {VKN_}", f"VD: Kadıköy /\t{VKN_}", f"VD: {VKN_}",
))
def test_the_identifier_forms_the_pr_closed_stay_masked(text: str) -> None:
    assert VKN_ not in Pseudonymizer().mask(text), text


def test_a_letters_only_row_ends_the_table() -> None:
    text = f"Firma;VKN\nACME;{VKN_}\nTarih;Açıklama\n05.03.2024;{AMOUNT}"
    masked = Pseudonymizer().mask(text)
    assert VKN_ not in masked
    assert AMOUNT in masked and "05.03.2024" in masked
