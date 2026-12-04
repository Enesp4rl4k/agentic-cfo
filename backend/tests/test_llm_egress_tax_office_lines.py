"""PR #173: the tax-office forms behave EXACTLY as on master (master's outcome is pinned here, in both directions).

"Vergi Dairesi", "VD" and the office name before a number cannot be told from a field name and an amount by structure
("Vergi Dairesi: Kadıköy Kasa - A"), so the PR leaves them alone; only "V.D." is a label (as on master). Every input is invented;
A passes the VKN checksum on purpose (an amount), V is an invented VKN. A follow-up needs a list of real office names."""
from __future__ import annotations

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

A = "3744112455"
V = "7291045386"
FIELDS = ("Avans", "Banka", "Ceza", "Damga", "Faiz", "Harç", "Hasılat", "Kasa", "Kasa Mevcudu", "Ocak", "Mart", "Prim", "SGK",
          "Satış", "Sermaye")
BREAKS = ("\n", "\n\n", "\r\n", "\r\n\r\n")


def _same(text: str) -> None:
    assert Pseudonymizer().mask(text) == text, repr(text)


def _masks(text: str, value: str = V) -> None:
    assert value not in Pseudonymizer().mask(text), repr(text)


@pytest.mark.parametrize("field", FIELDS)
def test_an_amount_after_a_tax_office_line_is_never_masked(field: str) -> None:
    for head in ("Vergi Dairesi: Kadıköy", "VD: Kadıköy", "V.D.: Kadıköy", "V. D.: Kadıköy", "Unvan: ACME Ltd\nVergi Dairesi: Kadıköy"):
        for brk in BREAKS:
            for sep in (": ", ":\t", ":", " - ", " / "):
                _same(f"{head}{brk}{field}{sep}{A}")
        for sep in (": ", ":\t", " : ", " - ", " / ", "-", "/", " – "):
            _same(f"{head} {field}{sep}{A}")
    _same(f"Vergi Dairesi:\t{field}: {A}")


@pytest.mark.parametrize("text", (
    f"VD: {A}", f"VD = {A}", f"VD: {V}", f"Vergi Dairesi / No: Kadıköy / {A}", f"Vergi Dairesi / No: Kadıköy / {V}",
    f"Vergi Dairesi/VKN: Kasa / {A}", f"Vergi Dairesi: Kadıköy / {V}", f"V.D.: Kadıköy : {V}", f"V.D.: Büyük Mükellefler - {V}",
    f"Vergi Dairesi ve No: Kadıköy {V}", f"VD / No: {V}", f"Vergi Dairesi/VKN-Kasa: {A}", f"Vergi Dairesi / VKN /\n{A}", f"Vergi Dairesi/VKN /\r\n{V}", f"V.D.: Kadıköy /\n{A}", f"Vergi Dairesi: Kadıköy /\r\n{A}",
))
def test_the_tax_office_forms_master_left_alone_stay_untouched(text: str) -> None:
    _same(text)  # an identifier here leaks, as on master; masking an amount would be worse


@pytest.mark.parametrize("text", (
    f"Kadıköy V.D. {V}", f"V.D. {V}", f"V.D. No: {V}", f"V.D.:\n{V}", f"V.D.:\r\n{V}", f"V.D.: {V} TL", f"V.D.: {V}", f"V. D.: {V}",
    f"V.D. {A}",
))
def test_the_v_d_label_masks_exactly_as_on_master(text: str) -> None:
    _masks(text, V if V in text else A)
