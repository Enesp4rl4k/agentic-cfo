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


SEPARATORS = (" : ", " - ", " / ", "-", "/", " – ", "–", " :\t", ":\t", " :", " -")


@pytest.mark.parametrize("field", FIELDS)
def test_a_number_after_an_office_name_and_a_bare_separator_is_an_amount(field: str) -> None:
    # bilinçli: tutar değişmezliği için sızıntı kabul edildi: "Kadıköy / V" cannot be told from "Kadıköy Kasa - A"
    for head in ("Vergi Dairesi: Kadıköy", "VD: Kadıköy", "V.D.: Kadıköy", "Vergi Dairesi:", "VD:"):
        for sep in SEPARATORS:
            _same(f"{head} {field}{sep}{AMOUNT}")
            _same(f'{{"not": "{head} {field}{sep}{AMOUNT}"}}')
    for head in ("Vergi Dairesi: Kasa", "VD: Satış", "V.D.: Kadıköy"):
        for sep in SEPARATORS:
            _same(f"{head}{sep}{AMOUNT}")


@pytest.mark.parametrize("text", (
    f"V.D.: Kadıköy : {VKN_}", f"Vergi Dairesi: Kadıköy / {VKN_}", f"V.D.: Büyük Mükellefler - {VKN_}",
    f"VD: Kadıköy /\t{VKN_}",
))
def test_a_bare_separator_after_an_office_name_leaks_on_purpose(text: str) -> None:
    # bilinçli: tutar değişmezliği için sızıntı kabul edildi (ana dalda da sızıyor)
    _same(text)


@pytest.mark.parametrize("text", (
    f"Vergi Dairesi / No: Kadıköy / {VKN_}", f"Vergi Dairesi/No: Kadıköy/{VKN_}", f"Vergi Dairesi / VKN: Kadıköy / {VKN_}",
    f"VD: {VKN_}", f"V.D.: {VKN_}", f"Vergi Dairesi: Kadıköy Vergi No: {VKN_}",
))
def test_the_labels_that_name_an_identifier_stay_masked(text: str) -> None:
    assert VKN_ not in Pseudonymizer().mask(text), text


LINE_END_CASES = (
    "Firma: ACME Ltd{b}VD:{b}{a} tutarındaki fatura ödendi", "VD:{b}{a}", "VD:  {b}{a}", "V.D.:{b}{a}", "VD={b}{a}",
    "Vergi Dairesi: Kadıköy /{b}{a};05.03.2024;Kira", "Vergi Dairesi: Kadıköy :{b}{a}", "VD: Kadıköy -{b}{a} ödendi",
    "Vergi Dairesi / No: Kadıköy /{b}{a}", "Vergi Dairesi / No: Kadıköy – {b}{a}", "Vergi Dairesi / No: Kadıköy /\t{b}{a}",
)


@pytest.mark.parametrize("case", LINE_END_CASES)
@pytest.mark.parametrize("brk", ("\n", "\r\n", "\n\n", "\r\n\r\n"))
def test_a_label_at_the_end_of_a_line_never_reaches_the_number_on_the_next_line(case: str, brk: str) -> None:
    _same(case.format(b=brk, a=AMOUNT))


def test_dollar_would_match_before_a_trailing_newline_but_backslash_z_does_not() -> None:
    # `$` matches before a final newline, so a label ending "...:\n" counted as standing right before the next line's number
    from app.platform.llm_egress import detectors as d
    assert d._VD_LABEL.search("VD:\n") is None
    assert d._TAX_OFFICE_LABEL.search("Vergi Dairesi / No: Kadıköy /\n") is None
    assert d._VD_LABEL.search("VD: ") is not None
    assert d._TAX_OFFICE_LABEL.search("Vergi Dairesi / No: Kadıköy / ") is not None


def test_a_letters_only_row_ends_the_table() -> None:
    text = f"Firma;VKN\nACME;{VKN_}\nTarih;Açıklama\n05.03.2024;{AMOUNT}"
    masked = Pseudonymizer().mask(text)
    assert VKN_ not in masked
    assert AMOUNT in masked and "05.03.2024" in masked
