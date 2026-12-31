"""The total of a PDF/OCR invoice, chosen by its label and read from the label's own line.

The LABEL decides, in a fixed order; the size of the number never does. On an invoice
with withholding (tevkifat) the amount payable is smaller than the tax-inclusive total
and it is the one owed, which is also what the UBL path books (payable amount, else
tax-inclusive total). Whenever the reading is not certain the caller is told so
(`doubtful`) and holds the row: an amount is never made up.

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


def parse_amount(raw: str) -> float | None:
    """An amount as written, in lira. One reader of money for the whole product: stripping
    every dot read "1300.00" as 130.000,00 and "12,300.00" as 12,30; `parse_money` decides
    which mark is the decimal one from the number itself."""
    if not raw:
        return None
    money = parse_money(raw)
    return None if money is None else money[0] / 100


# The LABEL decides, in this order; the size of the number never does. On an invoice
# with withholding (tevkifat) the amount payable is smaller than the tax-inclusive
# total and it is the one owed, which is also what the UBL path books (payable amount,
# else tax-inclusive total). "Amount Due" is what is LEFT to pay: it comes after the
# total, so a part-paid invoice is not booked at its balance.
_TOTAL_LABELS = (
    r"Ödenecek\s*Tutar[ıi]?",
    r"(?:Vergiler|KDV)\s*Dahil\s*Toplam(?:\s*Tutar[ıi]?)?|Genel\s*Toplam|Total\s*Amount",
    r"Amount\s*Due|Balance\s*Due",
    # A bare "TOPLAM": only when nothing around it names something else (_NOT_A_TOTAL).
    r"(?<![^\W\d_])TOPLAM(?![^\W\d_])",
)
_BARE_TOTAL = len(_TOTAL_LABELS) - 1
# A "toplam" that also says one of these is a discount, a tax, a base, a subtotal or a
# balance carried over: "İskonto Toplam: 50.000,00" is not what the invoice comes to.
_NOT_A_TOTAL = (
    "iskonto", "indirim", "kdv", "matrah", "tevkifat", "vergi", "ara toplam", "haric", "stopaj",
    "devreden", "bakiye", "sayfa toplam",
)
# The invoice shows a payment already made: which figure is "the" amount is a person's call.
_SHOWS_A_PAYMENT = re.compile(r"Amount\s*Paid|Ödenen\s*Tutar|Ödenen\s*:|Tahsil\s*Edilen", re.IGNORECASE)
_CURRENCY_CODE = {"tl": "TRY", "try": "TRY", "₺": "TRY", "usd": "USD", "$": "USD", "eur": "EUR", "€": "EUR",
                  "gbp": "GBP", "£": "GBP"}
_CUR_TOKEN = r"(?:TL|TRY|USD|EUR|GBP)(?![^\W\d_])|[₺$€£]"
# A number is taken whole or not at all: the guards refuse "15.600" read as 15,60.
_WITH_KURUS = r"\d{1,3}(?:,\d{3})+\.\d{2}|\d{1,3}(?:\.\d{3})*,\d{2}|\d+[.,]\d{2}"
_WHOLE_LIRA = r"\d{1,3}(?:\.\d{3})+"
_NUMBER = re.compile(rf"(?<![\d.,])(?:(?P<kurus>{_WITH_KURUS})|(?P<whole>{_WHOLE_LIRA}))(?![.,]?\d)")
# Between the label and its figure: punctuation, a bracketed note ("(TL)", "(KDV Dahil)"), a currency.
_AFTER_LABEL = re.compile(
    rf"[\s:.=]*(?:\((?P<note>[^)\d]*)\))?[\s:.=]*(?P<before>{_CUR_TOKEN})?\s*", re.IGNORECASE
)
_CUR_IN_NOTE = re.compile(rf"(?<![^\W\d_])(?:{_CUR_TOKEN})", re.IGNORECASE)
_CUR_AFTER = re.compile(rf"\s*(?P<after>{_CUR_TOKEN})", re.IGNORECASE)
_DATE_LIKE = re.compile(r"(?<!\d)\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?!\d)")


def document_currency(text: str) -> str | None:
    """The currency the document states, or None (never assumed here)."""
    if re.search(r"\bUSD\b|\$", text):
        return "USD"
    if re.search(r"\bEUR\b|€", text):
        return "EUR"
    if re.search(r"₺|\bTL\b|\bTRY\b", text):
        return "TRY"
    return None


def _folded(text: str) -> str:
    return re.sub(r"\s+", " ", fold(text)).strip()


def _names_something_else(words: str, *, tax_inclusive_ok: bool = True) -> bool:
    """Does this text (folded) say the figure is something other than the invoice total?"""
    if tax_inclusive_ok and "dahil" in words and "haric" not in words:
        return False   # "(KDV Dahil)" confirms a total; it does not disqualify it
    return any(word in words for word in _NOT_A_TOTAL)


def _amount_after_label(rest: str) -> tuple[float | None, str | None, bool]:
    """(amount, currency or None, doubtful) of what follows a total label ON ITS OWN LINE.

    A figure with kuruş is money. One without ("1.500") may be a quantity: it is taken only
    when a currency stands next to it or nothing else follows it on the line. With several
    numbers the single one that has kuruş is the amount; otherwise nobody can tell, and a
    row of several amounts ("TOPLAM 13.000,00 2.600,00 15.600,00") is read but doubtful.
    """
    lead = _AFTER_LABEL.match(rest)
    start = lead.end() if lead else 0
    first = _NUMBER.match(rest, start)
    if first is None:
        return None, None, False
    numbers = list(_NUMBER.finditer(rest, start))
    trail = _CUR_AFTER.match(rest, first.end())
    noted = _CUR_IN_NOTE.search(lead.group("note") or "") if lead else None
    token = (
        (lead.group("before") if lead else None)
        or (noted.group(0) if noted else None)
        or (trail.group("after") if trail else None)
    )
    chosen = first
    several_amounts = bool(first.group("kurus")) and sum(1 for n in numbers if n.group("kurus")) > 1
    if first.group("whole"):
        after = rest[first.end():]
        alone = len(numbers) == 1 and not re.search(r"[^\W\d_]", after)
        if not (token or alone):
            with_kurus = [n for n in numbers if n.group("kurus")]
            if len(with_kurus) != 1:
                return None, None, True
            chosen = with_kurus[0]
            trail = _CUR_AFTER.match(rest, chosen.end())
            token = trail.group("after") if trail else None
    money = parse_money(chosen.group(0))
    if money is None:
        return None, None, True
    return money[0] / 100, _CURRENCY_CODE.get(token.lower()) if token else None, several_amounts


def invoice_total(text: str, currency: str | None) -> tuple[float | None, bool]:
    """(the invoice total or None, doubtful). Doubtful = a person must confirm the amount."""
    lines = text.splitlines()
    doubtful = bool(_SHOWS_A_PAYMENT.search(text))
    for tier, label in enumerate(_TOTAL_LABELS):
        found: list[tuple[float, str | None]] = []
        for i, line in enumerate(lines):
            for m in re.finditer(label, line, re.IGNORECASE):
                rest = line[m.end():]
                before = _folded(line[:m.end()])
                if tier == _BARE_TOTAL:
                    above = next((_folded(prev) for prev in reversed(lines[:i]) if prev.strip()), "")
                    heading_above = not line[:m.start()].strip() and not re.search(r"\d", above)
                    if (
                        _names_something_else(before, tax_inclusive_ok=False)
                        or _names_something_else(_folded(rest))
                        or (heading_above and (above == "ara" or _names_something_else(above)))
                    ):
                        continue
                elif "haric" in _folded(rest):
                    continue
                amount, cur, unsure = _amount_after_label(rest)
                doubtful = doubtful or unsure
                if amount is not None and amount > 10:
                    found.append((amount, cur))
        if not found:
            continue
        stated = {cur for _, cur in found if cur}
        if stated and currency and stated != {currency}:
            # The same label in two currencies: the one in the invoice's own currency is the total.
            own = [f for f in found if f[1] == currency]
            doubtful = doubtful or not own
            found = own or found
        # Printed again on a later page it is the same total; two different figures under
        # one label are not a total anyone can pick between.
        return found[-1][0], doubtful or len({amount for amount, _ in found}) > 1
    return None, doubtful


def guessed_amount_candidates(text: str) -> list[int]:
    """Kuruş amounts a held invoice's guess may be taken from: whole numbers, never part of a date."""
    undated = _DATE_LIKE.sub(" ", text)
    found = (parse_money(m.group(0)) for m in _NUMBER.finditer(undated) if m.group("kurus"))
    return [money[0] for money in found if money and money[0] > 0]
