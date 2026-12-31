"""The total of a PDF/OCR invoice, chosen by its label.

The LABEL decides, in a fixed order; the size of the number never does. On an invoice
with withholding (tevkifat) the amount payable is smaller than the tax-inclusive total
and it is the one owed, which is also what the UBL path books (payable amount, else
tax-inclusive total).

Split out of `ocr_service` (which reads pages and the other invoice fields): this module
only answers "which figure is the invoice total, and is that reading certain".
"""
from __future__ import annotations

import re

from app.core.turkish import fold
from app.parsers.direction import parse_money

# An amount after a label: 7.800,00, 5000,00, 1300.00, 12,300.00, 15.600. The English form
# is tried first (the Turkish branch would stop at "12,30"); a total written without kuruş
# ("15.600 TL") is taken whole, and the closing guard refuses to cut any number short:
# "15.600" is not 15,60.
AMOUNT = (
    r"(\d{1,3}(?:,\d{3})+\.\d{2}"
    r"|\d{1,3}(?:[.]\d{3})*(?:[,]\d{2})"
    r"|\d+[.,]\d{2}"
    r"|\d{1,3}(?:[.]\d{3})+)(?![.,]?\d)"
)
_CUR = r"(?:TL|TRY|₺)?"

_TOTAL_LABELS = (
    r"Ödenecek\s*Tutar[ıi]?|Amount\s*Due",
    r"(?:Vergiler|KDV)\s*Dahil\s*Toplam(?:\s*Tutar[ıi]?)?|Genel\s*Toplam|Total\s*Amount",
    # A bare "TOPLAM": only when its line names nothing else (see _NOT_A_TOTAL).
    r"(?<![^\W\d_])TOPLAM",
)
_BARE_TOTAL = len(_TOTAL_LABELS) - 1
# A "toplam" on a line that also says one of these is a discount, a tax, a base
# or a subtotal: "İskonto Toplam: 50.000,00" is not what the invoice comes to.
_NOT_A_TOTAL = ("iskonto", "indirim", "kdv", "matrah", "tevkifat", "vergi", "ara toplam", "haric", "stopaj")


def parse_amount(raw: str) -> float | None:
    """An amount as written, in lira. One reader of money for the whole product: stripping
    every dot read "1300.00" as 130.000,00 and "12,300.00" as 12,30; `parse_money` decides
    which mark is the decimal one from the number itself."""
    if not raw:
        return None
    money = parse_money(raw)
    return None if money is None else money[0] / 100


def _names_something_else(text: str, m: re.Match[str]) -> bool:
    start = text.rfind("\n", 0, m.start()) + 1
    return any(word in fold(text[start:m.start(1)]) for word in _NOT_A_TOTAL)


def invoice_total(text: str) -> tuple[float | None, bool]:
    """(the invoice total in lira or None, ambiguous).

    Ambiguous: the winning label carries two different figures. Printed again on a later
    page it is the same total; two different figures under one label are not a total
    anyone can pick between, so the last is returned and the caller holds the row.
    """
    for tier, label in enumerate(_TOTAL_LABELS):
        found: list[float] = []
        for m in re.finditer(rf"(?:{label})[:\s]*{_CUR}[\s]*{AMOUNT}", text, re.IGNORECASE | re.MULTILINE):
            if tier == _BARE_TOTAL and _names_something_else(text, m):
                continue
            val = parse_amount(m.group(1))
            if val and val > 10:
                found.append(val)
        if found:
            return found[-1], len(set(found)) > 1
    return None, False
