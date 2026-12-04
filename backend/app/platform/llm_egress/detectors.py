"""Identifier detectors for the LLM egress layer: a number is masked only on POSITIVE evidence.

Order of work (the fidelity rule, see `figures`): first every amount, date, time, account code and document
number is classified as data and protected; only then do identifier patterns run, and a candidate that touches
protected data is dropped. A digit run with no label is an identifier only in the shapes below that need none
(an IBAN with its country letters, a printed card grouping, a +90 / spaced phone, a single 11-digit token with
both TCKN check digits, a tax number the books hold), and never when it is protected data.

What counts as evidence, per type (checksum where the type has one, AND shape, AND context):
  IBAN   letters + check digits + the country's exact length + mod 97 (spaces, dashes, line breaks, lower case
         tolerated); digits only (no "TR") need the label IBAN right before them: 24 digits with mod 97, or
         the 22-digit Turkish BBAN (no checksum exists for it: label + exact length + reserved digit 0)
  CARD   Luhn + issuer prefix + (a card label right before it, or the printed 4-4-4-4 / 4-6-5 grouping)
  TCKN   11 digits + both check digits + a label (TC, TCKN, T.C. Kimlik No, kimlik, tc_kimlik_no ...), written
         as one token or, with the label, in groups ("Kimlik: 100 000 001 46"); also a
         BARE 11-digit token with both check digits when `figures` has not classified it as data (decided owner
         trade-off: about 1 in 100 unlabelled 11-digit references is masked too, restored byte-exact; no amount
         or date can be, they are protected first)
  VKN    10 digits + check digit + a label (VKN, Vergi No, Vergi Numarası, Vergi Kimlik, tax_id ...); never a bare
         "Vergi" (it heads tax-amount columns: `| Vergi | 1800000000 |` stays an amount)
  TEL    a phone shape that no amount has (+90 / 0090 / leading 0, then 3-3-2-2 or 3-3-4 groups separated
         by spaces, dashes or brackets, never dots), or a label (Tel, GSM, Cep, Telefon ...) + 10/11 digits
  MAIL   local@domain, Unicode letters allowed on both sides (IDN domains)
  ACCT   "Hesap No" + digits (no checksum exists)
  PLATE  a label (plaka, araç) + a Turkish plate shape (no checksum exists)
  KNOWN  a tax number the books hold for this organisation, as a whole unprotected digit token
  A LABEL may be written with a dot ("Vergi No.:", "V.K.N.", "Tel."), joined to another ("VKN/TCKN:"), be a JSON / dict key
  in any case (`vergi_numarasi`, `taxNumber`), and a
  TABLE / CSV HEADER ROW whose cell is entirely an identity label names its column (`_column_spans`): a later row's cell is
  taken when it passes that identity's checksum / shape. "Vergi", "KDV", "Tutar" headers head amounts and are never labels.

NOT masked by pattern, by design (fidelity outranks coverage; see docs/kvkk/yapay-zeka-veri-akisi.md):
a compact mobile number with no label and no +90 ("05321234567"), an unlabelled VKN, an unlabelled 16-digit
card number, an unlabelled plate. These go as written when they appear in free text: 10- and 16-digit runs
collide with amounts and references far more often than 11-digit TCKN-checksummed ones.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.platform.llm_egress.credit_keys import credit_key_types
from app.platform.llm_egress.figures import _own_line_before, overlaps, protected_spans
from app.platform.llm_egress.tables import (  # noqa: F401  (is_header_row / row_lines_up: used by `figures`)
    _cell_value,
    _table_rows,
    amount_column_spans,
    header_delimiter,
    is_header_row,
    non_identity_cell_spans,
    row_lines_up,
)

IBAN, PAN, EMAIL, PHONE, TCKN, VKN, ACCOUNT_NO, PLATE = "IBAN", "CARD", "MAIL", "TEL", "TCKN", "VKN", "ACCT", "PLATE"
PRIORITY = (IBAN, PAN, EMAIL, PHONE, TCKN, VKN, ACCOUNT_NO, PLATE)


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    label: str
    key: str            # the entity: two spellings of one value share it (one entity number, two placeholders)
    canonical: str = ""


# ── checksums ────────────────────────────────────────────────────────────────

_IBAN_LENGTHS = {
    "TR": 26, "DE": 22, "GB": 22, "FR": 27, "NL": 18, "IT": 27, "ES": 24, "BE": 16, "AT": 20, "CH": 21, "LU": 20,
    "IE": 22, "PL": 28, "RO": 24, "GR": 27, "BG": 22, "CY": 28, "AZ": 28, "GE": 22, "SA": 24, "AE": 23, "QA": 29,
    "KW": 30, "BH": 22, "LT": 20, "LV": 21, "EE": 20, "SE": 24, "NO": 15, "DK": 18, "FI": 18, "PT": 25, "HU": 28,
    "CZ": 24, "SK": 24, "SI": 19, "HR": 21, "RS": 22, "BA": 20, "MK": 19, "AL": 28, "ME": 22, "XK": 20, "MT": 31,
    "IS": 26, "LI": 21, "MC": 27, "SM": 27, "AD": 24, "IL": 23, "JO": 30, "LB": 28, "EG": 29, "UA": 29, "MD": 24,
    "KZ": 20, "TN": 24, "PK": 24, "IQ": 23, "BY": 28, "SC": 31, "MR": 27, "LC": 32, "VG": 24, "GI": 23, "FO": 18,
}


def iban_ok(compact: str) -> bool:
    """ISO 13616: known country, its exact length, mod 97 == 1."""
    if _IBAN_LENGTHS.get(compact[:2]) != len(compact) or not compact[2:4].isdigit():
        return False
    if not compact.isalnum() or not compact.isascii():
        return False
    moved = compact[4:] + compact[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


def luhn_ok(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        flip = not flip
    return total % 10 == 0


def tckn_ok(d: str) -> bool:
    if len(d) != 11 or not d.isdigit() or d[0] == "0":
        return False
    n = [int(c) for c in d]
    return (sum(n[0:9:2]) * 7 - sum(n[1:8:2])) % 10 == n[9] and sum(n[:10]) % 10 == n[10]


def vkn_ok(d: str) -> bool:
    if len(d) != 10 or not d.isdigit():
        return False
    total = 0
    for i in range(9):
        tmp = (int(d[i]) + (9 - i)) % 10
        part = (tmp * 2 ** (9 - i)) % 9
        total += 9 if tmp != 0 and part == 0 else part
    return (10 - total % 10) % 10 == int(d[9])


# ── labels: the word right before a value (prose, a table header, or a JSON / dict key) ─────────────────

# Between a label and its value: quotes, "no" / "numarası" (a dot after them is allowed: "Vergi No.:", "T.C. No. "), and up
# to three separators of `: = # - –` ("Kimlik No:-", "Vergi No: –"), so a dash before the value never hides it.
_GAP = r"""(?:['"’]?\s*(?:[:=#\-–]|(?:no|nr|numaras[ıi]|numara)\b\.?)?\s*['"’]?\s*(?:[:=#\-–]\s*){0,3}['"’]?\s*)"""


# ...and, for the identity labels, ONE table / CSV cell boundary (`|` or `;`, then an optional sign): "Kimlik | -10000000146 |",
# "Vergi No; 7291045386;". The label is then in the PREVIOUS cell. Not for the account and plate labels: "Hesap" and
# "Araç" are everyday row labels whose next cell is often an amount, and an integer there must stay an amount.
_CELL_GAP = r"(?:[|;/]\s*(?:[:=#\-–]\s*){0,3})?"


def _label(words: str, cells: bool = True) -> re.Pattern[str]:
    return re.compile(r"(?<![\w])(?:" + words + r")\.?" + _GAP + (_CELL_GAP if cells else "") + r"$", re.IGNORECASE)


def _bare_label(words: str) -> re.Pattern[str]:
    """The label with nothing after it but its own "No": the FIRST label of a slash-joined pair ("VKN/TCKN:")."""
    return re.compile(r"(?<![\w])(?:" + words + r")(?:\s*(?:no|nr|numaras[ıi]|numara)\b\.?)?\s*$", re.IGNORECASE)


_IBAN_WORDS = r"iban"
_CARD_WORDS = r"kart|kredi\s*kart[ıi]|card|card_?(?:no|number)|kart_?no|pan|visa|mastercard|troy"
_TCKN_WORDS = (r"tckn|t\.\s?c\.\s?k\.\s?n\.?|tc|t\.\s?c\.?|tc\s*kimlik|t\.\s?c\.\s*kimlik|kimlik|tc_?kimlik(?:_?no)?|"
               r"vatanda[sş]l[ıi]k|identity|national_?id")
# "Vergi" ALONE is not an identity label: it heads a tax-AMOUNT column as often as a tax-number one ("| Vergi | 1800000000 |"),
# and about one 10-digit integer in ten passes the VKN checksum, so a bare "Vergi" would take that amount out of the model's
# sight. It is an identity label only together with "No" / "Numarası" / "Kimlik" (or as the word VKN, V.K.N.); the same
# ambiguity was looked for in every other label below (Tel, GSM, Cep, TC, Kimlik, Kart, IBAN each name an identifier and
# nothing else).
_VKN_WORDS = (r"vkn|v\.\s?k\.\s?n\.?|vkno|vergi\s*kimlik(?:\s*(?:no|nr|numaras[ıi]|numara))?|"
              r"vergi\s*(?:no|nr|numaras[ıi]|numara)|vergi_?(?:kimlik_?)?no|(?:tax|vat)[_\s]?(?:id|no|number)")
_PHONE_WORDS = r"tel|tel\.|telefon|gsm|cep|cep\s*tel|mobil|mobile|phone|phone_?number|whatsapp|faks|fax"
_ACCOUNT_WORDS = r"hesap|hes\.|account|account_?(?:no|number)|hesap_?no"
_PLATE_WORDS = r"plaka|plakal[ıi]|ara[cç]|plate|ruhsat"

_IBAN_LABEL = _label(_IBAN_WORDS)
_CARD_LABEL = _label(_CARD_WORDS)
_TCKN_LABEL = _label(_TCKN_WORDS)
_VKN_LABEL = _label(_VKN_WORDS)
_PHONE_LABEL = _label(_PHONE_WORDS)
_ACCOUNT_LABEL = _label(_ACCOUNT_WORDS, cells=False)
_PLATE_LABEL = _label(_PLATE_WORDS, cells=False)

# The tax-office forms ("V.D." as a label; "Vergi Dairesi", "VD" and the office name before a number) behave EXACTLY as on master: this
# label is master's `_label` with master's gaps and master's 40-character window, kept apart from the labels above (whose gaps and
# window were widened). Tax-office handling is not changed here: it needs a list of real office names (see the document).
_VD_GAP = r"""(?:['"’]?\s*(?:[:=#\-–]|no\b|nr\b|numaras[ıi]\b|numara\b)?\s*['"’]?\s*(?:[:=#\-–]\s*){0,3}['"’]?\s*)"""
_VD_CELL_GAP = r"(?:[|;]\s*(?:[:=#\-–]\s*){0,3})?"
_VD_LABEL = re.compile(r"(?<![\w])(?:v\.\s?d\.?)" + _VD_GAP + _VD_CELL_GAP + r"$", re.IGNORECASE)
_VD_WINDOW = 40
# A label that has a tax-office word in it ("Vergi Dairesi/VKN/TCKN:", "Vergi Dairesi ve VKN /", "VD-VKN:", "V.D. No /"), joined by ANY
# separator or by "ve", takes master's code path whole: master's labels, master's gaps, master's 40-character window (`_master_types`).
_TAX_WORD = r"(?:vergi\s*dairesi|vergi\s*d\.|v\.\s?d\.?|vd)(?![\w])"
_TAX_BEFORE = re.compile(
    r"(?<![\w])" + _TAX_WORD + r"(?:\s*(?:[/,\-–&+:;|=]|\b(?:ve|veya|ya\s+da|or|and|no|nr|numaras[ıi]|numara)\b\.?))+\s*$",
    re.IGNORECASE)


def _master_label(words: str, cells: bool = True) -> re.Pattern[str]:
    return re.compile(r"(?<![\w])(?:" + words + r")" + _VD_GAP + (_VD_CELL_GAP if cells else "") + r"$", re.IGNORECASE)


_MASTER_LABELS = (
    (IBAN, _master_label(r"iban")),
    (PAN, _master_label(r"kart|kredi\s*kart[ıi]|card|card_?(?:no|number)|kart_?no|pan|visa|mastercard|troy")),
    (TCKN, _master_label(r"tckn|tc|t\.\s?c\.?|tc\s*kimlik|t\.\s?c\.\s*kimlik|kimlik|tc_?kimlik(?:_?no)?|vatanda[sş]l[ıi]k|identity|national_?id")),
    (VKN, _master_label(r"vkn|vergi\s*kimlik(?:\s*(?:no|nr|numaras[ıi]|numara))?|vergi\s*(?:no|nr|numaras[ıi]|numara)|"
                        r"vergi_?(?:kimlik_?)?no|tax_?(?:id|no|number)|v\.\s?d\.?")),
    (PHONE, _master_label(r"tel|tel\.|telefon|gsm|cep|cep\s*tel|mobil|mobile|phone|phone_?number|whatsapp|faks|fax")),
    (ACCOUNT_NO, _master_label(r"hesap|hes\.|account|account_?(?:no|number)|hesap_?no", cells=False)),
)


def _master_types(text: str, start: int) -> set[str]:
    window = text[max(0, start - _VD_WINDOW):start]
    return {t for t, rx in _MASTER_LABELS if rx.search(window)}


_DIGIT_LABELS = (
    (PAN, _CARD_LABEL), (TCKN, _TCKN_LABEL), (VKN, _VKN_LABEL), (PHONE, _PHONE_LABEL), (ACCOUNT_NO, _ACCOUNT_LABEL),
)
# the labels that may stand first in a slash-joined pair, with their types ("VKN/TCKN:", "Vergi No / TC Kimlik No:")
_BARE_LABELS = (
    (IBAN, _bare_label(_IBAN_WORDS)), (PAN, _bare_label(_CARD_WORDS)), (TCKN, _bare_label(_TCKN_WORDS)),
    (VKN, _bare_label(_VKN_WORDS)), (PHONE, _bare_label(_PHONE_WORDS)),
)
_JOINER = re.compile(r"(?:\s*[/\,&+]\s*|\s*[\-–]\s*|\s+(?:ve|veya|ya\s+da|or|and)\s+)$", re.IGNORECASE)
_LABEL_WINDOW = 80


def _chain(head: str) -> tuple[set[str], str]:
    """Types of the labels joined to a label that starts right after `head` ("VKN/" + "TCKN: ..."), and what stands before them all."""
    types: set[str] = set()
    for _ in range(3):
        joiner = _JOINER.search(head)
        if joiner is None:
            return types, head
        stripped = head[:joiner.start()]
        hits = [(t, m.start()) for t, rx in _BARE_LABELS if (m := rx.search(stripped))]
        if not hits:
            return types, head
        types |= {t for t, _ in hits}
        head = stripped[:min(start for _, start in hits)]
    return types, head


# A JSON / dict / key=value KEY right before the value names the type like a label does, whatever its case or
# separator: vergi_numarasi, vergiNumarasi, VergiNo, taxNumber, buyer_tax_id, tc_kimlik, bank_iban, contactPhone.
_NUMBER_WORDS = frozenset({"no", "nr", "num", "number", "numara", "numarasi", "id", "kimlik", "identification", "numero"})


# A key is an identifier label only if EVERY word of it is an identifier word, a generic suffix ("no", "numarası", "kimlik") or a role
# qualifier ("customer_vkn", "bankIban", "contactPhone"). "VKN-Kasa", "VKNKasa", "Tel-Kasa" carry a field word: the number may be an
# amount, so such a key is read as on master (not an identifier label).
_KEY_VOCABULARY = frozenset({
    "vkn", "vkno", "vergi", "tax", "vat", "tc", "tckn", "tcno", "tckimlik", "kimlik", "vatandaslik", "identity", "identification",
    "national", "nationalid", "no", "nr", "num", "number", "numara", "numarasi", "numero", "id", "iban", "card", "kart", "pan",
    "credit", "debit", "kredi", "karti", "phone", "tel", "telefon", "telefonu", "gsm", "cep", "mobile", "mobil", "whatsapp", "fax", "faks", "msisdn",
    "customer", "buyer", "seller", "musteri", "alici", "satici", "bank", "banka", "contact", "counterparty", "owner", "company",
    "firma", "sirket", "cari", "user", "kullanici", "billing", "supplier", "tedarikci",
})


def _key_types(before: str) -> set[str]:
    from app.platform.llm_egress.figures import _KEY_BEFORE, _key_words, has_strong_amount_word

    m = _KEY_BEFORE.search(before)
    if m is None:
        return set()
    ordered = _key_words(m.group("key"))
    words = set(ordered)
    if words & {"dairesi", "daire"} or _TAX_BEFORE.search(before[:m.start("key")]):  # a tax-OFFICE field: master's path (`types_at`)
        return set()
    if (credit := credit_key_types(m.group("key"))):  # `kredi_tckn`, `kredi_tel`, bare `kredi`: see `credit_keys`
        return credit
    if not words <= _KEY_VOCABULARY:  # another word in the key (Kasa, Kadıköy, ...): not an identifier label
        return set()
    if has_strong_amount_word(ordered):  # a key that names an amount AND an identifier is an amount ("telefon_faturasi")
        return set()
    joined = "".join(_key_words(m.group("key")))
    types: set[str] = set()
    if "iban" in joined:
        types.add(IBAN)
    if "vkn" in joined or "vkno" in words or (words & {"vergi", "tax", "vat"} and words & _NUMBER_WORDS) or any(
            c in joined for c in ("vergino", "verginumarasi", "vergikimlik", "taxid", "taxno", "taxnumber", "vatnumber")):
        types.add(VKN)
    if words & {"tckn", "tc", "tcno", "tckimlik", "kimlik", "vatandaslik", "identity", "nationalid"} or "tckn" in joined \
            or ("national" in words and "id" in words):
        types.add(TCKN)
    if words & {"phone", "tel", "gsm", "telefon", "cep", "mobile", "mobil", "whatsapp", "fax", "faks", "msisdn"}:
        types.add(PHONE)
    if words & {"card", "kart", "karti", "pan"} or any(c in joined for c in ("cardnumber", "cardno", "kartno", "creditcard")):
        types.add(PAN)
    return types


def types_at(text: str, start: int) -> set[str]:
    """The identifier types whose label (prose, table header, key) stands right before `start`."""
    # the header row above is the label of ITS OWN columns: its last cell ("Telefon") is not the label of the first cell below it
    before = _own_line_before(text, start)[-_LABEL_WINDOW:]
    types: set[str] = set()
    tax = False
    for t, rx in (*_DIGIT_LABELS, (IBAN, _IBAN_LABEL)):
        if (m := rx.search(before)) is not None:
            types.add(t)
            joined, rest = _chain(before[:m.start()])
            types |= joined
            tax = tax or _TAX_BEFORE.search(rest) is not None
    if tax:  # a tax-office word in the label: master's path, whole
        return _master_types(text, start)
    if _VD_LABEL.search(text[max(0, start - _VD_WINDOW):start]):  # master's V.D. label, unchanged
        types.add(VKN)
    return types | _key_types(before)


def _labelled(rx: re.Pattern[str], text: str, start: int) -> bool:
    return bool(rx.search(text[max(0, start - _LABEL_WINDOW):start]))


# ── candidate shapes ─────────────────────────────────────────────────────────

_SEP = r"(?:[ \t\- ]|\r?\n){0,2}"
_IBAN_BODY = r"[A-Za-z]{2}\d{2}(?:" + _SEP + r"[A-Za-z0-9]){11,30}"
_IBAN_CAND = re.compile(r"(?<![\w])" + _IBAN_BODY)
_IBAN_GLUED = re.compile(_IBAN_BODY)  # right after a valid IBAN: no word boundary there ("TR33...TR12...")
_DIGITS_CAND = re.compile(r"(?<![\w.,])\d(?:" + _SEP + r"\d){5,25}(?![\w]|[.,]\d)")
_EMAIL = re.compile(r"(?<![\w.+\-])[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)*\.[^\W\d_]{2,}(?![\w\-])")
_PHONE_SHAPE = re.compile(
    # +90 / 0090 / leading 0, the area code (bracketed or not), then 3-3-2-2 or 3-3-4 groups; after a closing
    # bracket the separator is optional ("+90(532)123-45-67"). Never a dot: "532.123.45.67" reads as a number.
    r"(?<![\w+.,])(?:(?:\+|00)90[ \-]?\(?0?|\(?0 ?)([2-5]\d{2})(?:\)[ \-]?|[ \-])"
    r"(\d{3})[ \-](?:(\d{2})[ \-](\d{2})|(\d{4}))(?![\w]|[.,]\d)"
    r"|(?<![\w+.,])\+90([2-5]\d{9})(?![\w]|[.,]\d)"
)
_CARD_GROUPED = re.compile(r"(?<![\w.,])(?:\d{4}([ \-])\d{4}\1\d{4}\1\d{4}|\d{4}([ \-])\d{6}\2\d{5})(?![\w]|[.,]\d)")
_PLATE = re.compile(r"(?<![\w])(0[1-9]|[1-7]\d|8[01])[ \-]?([A-ZÇĞİÖŞÜ]{1,3})[ \-]?(\d{2,4})(?![\w])")
_IIN = re.compile(r"^(4|5[1-5]|2(?:2[2-9]|[3-6]\d|7[01]|720)|3[47]|9792|6(?:011|5))")


def _compact(raw: str) -> str:
    return re.sub(r"[\s\- ]", "", raw)


def _iban_spans(text: str, protected: list) -> list[Span]:
    out: list[Span] = []
    pos = 0
    glued = False
    # A candidate may run on into the next word ("<IBAN> IBAN TR33..."): take the valid IBAN at its start and search
    # again right after it, so a second IBAN swallowed by the first candidate is still found. A second IBAN written
    # right behind the first with no separator at all ("TR33...TR12...") has no word boundary before it: it is
    # looked for exactly at the end of the first.
    while (m := (_IBAN_GLUED.match(text, pos) if glued else None) or _IBAN_CAND.search(text, pos)) is not None:
        glued = False
        pos = m.start() + 1
        positions = [i for i in range(m.start(), m.end()) if not (text[i].isspace() or text[i] in "- ")]
        chars = "".join(text[i] for i in positions).upper()
        length = _IBAN_LENGTHS.get(chars[:2])
        if length and len(chars) >= length and iban_ok(chars[:length]):
            out.append(Span(positions[0], positions[length - 1] + 1, IBAN, chars[:length]))
            pos = positions[length - 1] + 1
            glued = True
    for m in _DIGITS_CAND.finditer(text):  # digits only: the label IBAN is the evidence
        digits = _compact(m.group(0))
        if IBAN not in types_at(text, m.start()) or overlaps(protected, m.start(), m.end(), labelled=True):
            continue
        if len(digits) == 24 and iban_ok("TR" + digits):
            out.append(Span(m.start(), m.end(), IBAN, "TR" + digits))
        elif len(digits) == 22 and digits[5] == "0":
            out.append(Span(m.start(), m.end(), IBAN, digits))
    return out


def _digit_spans(text: str, protected: list) -> list[Span]:
    """Card, TCKN, VKN, phone and account numbers written as a digit run: each needs its label right before it.

    A run may continue into unrelated numbers ("Tel 0532 987 65 43 1500 TL"), so the longest PREFIX of whole
    digit groups that is a valid value of a labelled type is taken, and it must not touch protected data."""
    out: list[Span] = []
    for m in _DIGITS_CAND.finditer(text):
        at = m.start()
        types = sorted(types_at(text, at))
        if not types:
            continue
        groups = [(g.start() + at, g.end() + at) for g in re.finditer(r"\d+", m.group(0))]
        for j in range(len(groups), 0, -1):
            end = groups[j - 1][1]
            if overlaps(protected, at, end, labelled=True):
                continue
            span = _classify(text[at:end], types, at, end)
            if span is not None:
                out.append(span)
                break
    return out


def _classify(raw: str, types: list[str], start: int, end: int) -> Span | None:
    digits = _compact(raw)
    single = raw == digits
    if PAN in types and 13 <= len(digits) <= 19 and luhn_ok(digits) and _IIN.match(digits):
        return Span(start, end, PAN, digits)
    # A TCKN with its identity label right before it may be written in groups ("Kimlik: 100 000 001 46"): the label
    # is the evidence, the checksum the shape. Unlabelled, only a single 11-digit token counts (`_bare_tckn_spans`).
    if TCKN in types and tckn_ok(digits):
        return Span(start, end, TCKN, digits)
    if VKN in types and single and vkn_ok(digits):
        return Span(start, end, VKN, digits)
    if PHONE in types and _phone_digits(digits):
        return Span(start, end, PHONE, raw)
    if ACCOUNT_NO in types and 6 <= len(digits) <= 26:
        return Span(start, end, ACCOUNT_NO, raw)
    return None


def _phone_digits(d: str) -> bool:
    if d.startswith("90") and len(d) == 12:
        d = d[2:]
    elif d.startswith("0") and len(d) == 11:
        d = d[1:]
    return len(d) == 10 and d[0] in "2345"


def _card_spans(text: str, protected: list) -> list[Span]:
    out: list[Span] = []
    for m in _CARD_GROUPED.finditer(text):
        digits = _compact(m.group(0))
        if luhn_ok(digits) and _IIN.match(digits) and not overlaps(protected, m.start(), m.end(), labelled=True):
            out.append(Span(m.start(), m.end(), PAN, digits))
    return out


def _phone_spans(text: str, protected: list) -> list[Span]:
    out: list[Span] = []
    for m in _PHONE_SHAPE.finditer(text):
        if not overlaps(protected, m.start(), m.end(), labelled=True):
            out.append(Span(m.start(), m.end(), PHONE, m.group(0)))
    return out


def _plate_spans(text: str, protected: list) -> list[Span]:
    out: list[Span] = []
    for m in _PLATE.finditer(text):
        if _labelled(_PLATE_LABEL, text, m.start()) and not overlaps(protected, m.start(), m.end(), labelled=True):
            out.append(Span(m.start(), m.end(), PLATE, f"{m.group(1)}{m.group(2)}{m.group(3)}"))
    return out


def _email_spans(text: str) -> list[Span]:
    return [Span(m.start(), m.end(), EMAIL, m.group(0).lower()) for m in _EMAIL.finditer(text)] if "@" in text else []


def resolve_overlaps(spans: list[Span]) -> list[Span]:
    """Keep earlier spans of the input order; drop any that overlaps one already kept."""
    kept: list[Span] = []
    for s in spans:
        if all(s.end <= k.start or s.start >= k.end for k in kept):
            kept.append(s)
    return sorted(kept, key=lambda s: s.start)


def known_identifier_spans(text: str, known: dict[str, str], protected: list | None = None) -> list[Span]:
    """Tax numbers the books hold, wherever they stand as a whole digit token that is not protected data."""
    if not known or not text:
        return []
    protected = protected_spans(text) + amount_column_spans(text) if protected is None else protected
    out: list[Span] = []
    for m in re.finditer(r"(?<![\w.,])\d{10,11}(?![\w]|[.,]\d)", text):
        label = known.get(m.group(0))
        if label and not overlaps(protected, m.start(), m.end()):
            out.append(Span(m.start(), m.end(), label, m.group(0)))
    return out


_BARE_11 = re.compile(r"(?<![\w.,])\d{11}(?![\w]|[.,]\d)")


def _bare_tckn_spans(text: str, protected: list) -> list[Span]:
    """An unlabelled 11-digit token with both TCKN check digits, unless it is protected data."""
    return [
        Span(m.start(), m.end(), TCKN, m.group(0)) for m in _BARE_11.finditer(text)
        if tckn_ok(m.group(0)) and not overlaps(protected, m.start(), m.end())
    ]


# ── header-row columns: see `tables` (the table parser); the identity cells it finds are classified here ────────

_VALUE_SHAPE = re.compile(r"\d(?:[\d \-]*\d)?")


def _iban_digits_ok(digits: str) -> bool:
    return (len(digits) == 24 and iban_ok("TR" + digits)) or (len(digits) == 22 and digits[5] == "0")


def _column_spans(text: str, protected: list) -> list[Span]:
    """Identifiers in the column of an identity header ("Firma,Vergi No,Tutar" / "ACME,7291045386,1500").

    The header row names the column once; every later row that LINES UP with it (same number of cells, see `_table_rows`) holds the
    value in the same cell. Only a cell that is nothing but a value of that type with its checksum / shape counts, and never one
    that touches protected data or sits in an amount column."""
    if "\n" not in text or not any(c.isdigit() for c in text):
        return []
    out: list[Span] = []
    for base, line, cells, table in _table_rows(text):
        for index, types in table.identity.items():
            a, b = _cell_value(line, cells[index])
            raw = line[a:b]
            if not _VALUE_SHAPE.fullmatch(raw):
                continue
            start, end = base + a, base + b
            if overlaps(protected, start, end, labelled=True):
                continue
            span = _classify(raw, sorted(types - {IBAN}), start, end)
            if span is None and IBAN in types and _iban_digits_ok(_compact(raw)):
                digits = _compact(raw)
                span = Span(start, end, IBAN, "TR" + digits if len(digits) == 24 else digits)
            if span is not None:
                out.append(span)
    return out


def find_identifiers(text: str, known: dict[str, str] | None = None) -> list[Span]:
    """Every identifier in `text` with positive evidence, overlaps resolved by PRIORITY."""
    if not text:
        return []
    protected = protected_spans(text) + amount_column_spans(text)
    found = (
        _iban_spans(text, protected) + _card_spans(text, protected) + _email_spans(text)
        + _phone_spans(text, protected) + _digit_spans(text, protected) + _plate_spans(text, protected)
        + _bare_tckn_spans(text, protected + non_identity_cell_spans(text))
        + _column_spans(text, protected)
        + known_identifier_spans(text, known or {}, protected)
    )
    found.sort(key=lambda s: (PRIORITY.index(s.label), s.start))
    return resolve_overlaps(found)
