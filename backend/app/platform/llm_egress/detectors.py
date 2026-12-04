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
  in any case (`vergi_numarasi`, `taxNumber`) or be the tax office before the number ("VD: Kadıköy 7291045386"); and a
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

from app.platform.llm_egress.figures import overlaps, protected_spans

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
_CELL_GAP = r"(?:[|;]\s*(?:[:=#\-–]\s*){0,3})?"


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
# sight. It is an identity label only together with "No" / "Numarası" / "Kimlik" (or as the word VKN, V.K.N., VD); the same
# ambiguity was looked for in every other label below (Tel, GSM, Cep, TC, Kimlik, Kart, IBAN each name an identifier and
# nothing else).
_VKN_WORDS = (r"vkn|v\.\s?k\.\s?n\.?|vkno|vergi\s*kimlik(?:\s*(?:no|nr|numaras[ıi]|numara))?|"
              r"vergi\s*(?:no|nr|numaras[ıi]|numara)|vergi_?(?:kimlik_?)?no|tax_?(?:id|no|number)|v\.\s?d\.?|vd")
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

# "Vergi Dairesi / No: Kadıköy / 7291045386", "VD: Kadıköy 7291045386", "V.D. Büyük Mükellefler 7291045386": the tax
# OFFICE (one to three words) stands between the label and the number. The office name is not the number's label, the
# office label is: the number that follows the name is the tax number (and it still needs its checksum).
_OFFICE_WORD = r"[^\W\d_][\w'’.]*"
_TAX_OFFICE_LABEL = re.compile(
    r"(?<![\w])(?:vergi\s*dairesi|vergi\s*d\.|v\.\s?d\.?|vd)"
    r"(?:\s*[/,\-–]\s*(?:vergi\s*)?(?:no|nr|numaras[ıi]|numara|vkn)\b\.?)?"
    r"\s*[:=\-–]?\s*" + _OFFICE_WORD + r"(?:\s+" + _OFFICE_WORD + r"){0,2}\s*(?:[/,\-–:]\s*)?$",
    re.IGNORECASE,
)

_DIGIT_LABELS = (
    (PAN, _CARD_LABEL), (TCKN, _TCKN_LABEL), (VKN, _VKN_LABEL), (PHONE, _PHONE_LABEL), (ACCOUNT_NO, _ACCOUNT_LABEL),
    (VKN, _TAX_OFFICE_LABEL),
)
# the labels that may stand first in a slash-joined pair, with their types ("VKN/TCKN:", "Vergi No / TC Kimlik No:")
_BARE_LABELS = (
    (IBAN, _bare_label(_IBAN_WORDS)), (PAN, _bare_label(_CARD_WORDS)), (TCKN, _bare_label(_TCKN_WORDS)),
    (VKN, _bare_label(_VKN_WORDS)), (PHONE, _bare_label(_PHONE_WORDS)),
)
_JOINER = re.compile(r"(?:\s*[/\,&+]\s*|\s*[\-–]\s*|\s+(?:ve|veya|ya\s+da|or|and)\s+)$", re.IGNORECASE)
_LABEL_WINDOW = 80


def _chain(head: str) -> set[str]:
    """Types of the labels joined to a label that starts right after `head` ("VKN/" + "TCKN: ...")."""
    types: set[str] = set()
    for _ in range(3):
        joiner = _JOINER.search(head)
        if joiner is None:
            return types
        head = head[:joiner.start()]
        hits = [(t, m.start()) for t, rx in _BARE_LABELS if (m := rx.search(head))]
        if not hits:
            return types
        types |= {t for t, _ in hits}
        head = head[:min(start for _, start in hits)]
    return types


# A JSON / dict / key=value KEY right before the value names the type like a label does, whatever its case or
# separator: vergi_numarasi, vergiNumarasi, VergiNo, taxNumber, buyer_tax_id, tc_kimlik, bank_iban, contactPhone.
_NUMBER_WORDS = frozenset({"no", "nr", "num", "number", "numara", "numarasi", "id", "kimlik", "identification", "numero"})


def _key_types(before: str) -> set[str]:
    from app.platform.llm_egress.figures import _KEY_BEFORE, _key_words

    m = _KEY_BEFORE.search(before)
    if m is None:
        return set()
    words = set(_key_words(m.group("key")))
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
    if words & {"card", "kart", "pan"} or any(c in joined for c in ("cardnumber", "cardno", "kartno", "creditcard")):
        types.add(PAN)
    return types


def types_at(text: str, start: int) -> set[str]:
    """The identifier types whose label (prose, table header, key, tax office) stands right before `start`."""
    before = text[max(0, start - _LABEL_WINDOW):start]
    types: set[str] = set()
    for t, rx in _DIGIT_LABELS:
        if (m := rx.search(before)) is not None:
            types.add(t)
            types |= _chain(before[:m.start()])
    if (m := _IBAN_LABEL.search(before)) is not None:
        types.add(IBAN)
        types |= _chain(before[:m.start()])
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
    protected = protected_spans(text) if protected is None else protected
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


# ── header-row columns: a table / CSV whose header cell is an identity label ─────────────────────────────

# A header cell counts only when the WHOLE cell is an identity label (a few leading words allowed: "Alıcı IBAN", "Müşteri
# VKN"), in the folded spelling. "Vergi", "KDV", "Tutar", "Vergi Tutarı" are not here: they head amounts, and an amount column
# is never touched. A value in such a column is taken only when it passes that identity's checksum / shape.
_FOLD = str.maketrans("ıİIğĞşŞöÖüÜçÇâÂîÎûÛ", "iiiggssoouuccaaiiuu")
_NO = r"(?:\s*(?:no|nr|numarasi|numara))?"
_COLUMN_WORDS = (
    (TCKN, r"(?:t\.?c\.?(?:\s?k\.?n\.?)?|kimlik|vatandaslik|t\.?c\.?\s*kimlik|national\s*id|identity)" + _NO),
    (VKN, r"(?:vkn|v\.k\.n\.?|vkno|vergi\s*kimlik|vergi|tax|vat)" + _NO + r"(?:\s*(?:id|number))?"),
    (IBAN, r"(?:iban|hesap\s*iban)" + _NO),
    (PHONE, r"(?:tel|telefon|gsm|cep|cep\s*tel|cep\s*telefonu|mobil|mobile|phone|whatsapp|faks|fax)" + _NO + r"(?:\s*number)?"),
    (PAN, r"(?:kart|kredi\s*karti|card|pan)" + _NO + r"(?:\s*number)?"),
)
_COLUMN_LABELS = tuple(
    (t, re.compile(r"(?:[a-z]+\s+){0,3}" + w + r"\.?")) for t, w in _COLUMN_WORDS
)
# "vergi" / "tax" / "vat" alone head amount columns: they are in the pattern above only to be followed by a number word.
_BARE_AMBIGUOUS = re.compile(r"(?:[a-z]+\s+){0,3}(?:vergi|tax|vat)\.?")


def _header_types(cell: str) -> set[str]:
    """The identity types a header cell names: "VKN" -> {VKN}, "VKN/TCKN" -> both, "Vergi" / "Tutar" -> none."""
    folded = re.sub(r"[_*`\s]+", " ", cell.translate(_FOLD).lower().replace('"', " ")).strip(" :")
    types: set[str] = set()
    for part in re.split(r"\s*[/&+]\s*|\s+(?:ve|veya|or)\s+", folded):
        part = part.strip()
        if not part or _BARE_AMBIGUOUS.fullmatch(part):
            return set()
        hit = {t for t, rx in _COLUMN_LABELS if rx.fullmatch(part)}
        if not hit:
            return set()
        types |= hit
    return types


def _split_cells(line: str, delimiter: str) -> list[tuple[int, int]]:
    """(start, end) of each cell of `line`; a double-quoted cell may hold the delimiter. Outer pipes are no cells."""
    cells: list[tuple[int, int]] = []
    start, quoted = 0, False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == delimiter and not quoted:
            cells.append((start, i))
            start = i + 1
    cells.append((start, len(line)))
    if delimiter == "|":
        if line.strip().startswith("|") and cells and not line[cells[0][0]:cells[0][1]].strip():
            cells = cells[1:]
        if line.strip().endswith("|") and cells and not line[cells[-1][0]:cells[-1][1]].strip():
            cells = cells[:-1]
    return cells


def _cell_value(line: str, cell: tuple[int, int]) -> tuple[int, int]:
    """The cell without its padding, its quotes and one leading sign."""
    a, b = cell
    while a < b and (line[a].isspace() or line[a] in "\"'*`"):
        a += 1
    while b > a and (line[b - 1].isspace() or line[b - 1] in "\"'*`"):
        b -= 1
    if a < b and line[a] in "+-−":
        a += 1
    return a, b


_COLUMN_DELIMITERS = ("|", "\t", ";", ",")
_VALUE_SHAPE = re.compile(r"\d(?:[\d \-]*\d)?")


def _iban_digits_ok(digits: str) -> bool:
    return (len(digits) == 24 and iban_ok("TR" + digits)) or (len(digits) == 22 and digits[5] == "0")


def _column_spans(text: str, protected: list) -> list[Span]:
    """Identifiers in the column of an identity header ("Firma,Vergi No,Tutar" / "ACME,7291045386,1500").

    The header row names the column once; every later row of the same table (up to a blank line, a line without the
    delimiter, or the next header) holds the value in the same cell. Only a cell that is nothing but a value of that
    type with its checksum / shape counts, and never one that touches protected data."""
    if not any(c.isdigit() for c in text):
        return []
    out: list[Span] = []
    columns: dict[int, set[str]] = {}
    delimiter = ""
    offset = 0
    for line in text.split("\n"):
        base, offset = offset, offset + len(line) + 1
        header = _find_header(line)
        if header is not None:
            delimiter, columns = header
            continue
        if not columns:
            continue
        if not line.strip() or delimiter not in line:  # the table ended
            columns, delimiter = {}, ""
            continue
        cells = _split_cells(line, delimiter)
        if all(not line[a:b].strip(" -:") for a, b in cells):  # a markdown separator row
            continue
        for index, types in columns.items():
            if index >= len(cells):
                continue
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


def _find_header(line: str) -> tuple[str, dict[int, set[str]]] | None:
    for delimiter in _COLUMN_DELIMITERS:
        if delimiter not in line or len(line) > 400:
            continue
        cells = _split_cells(line, delimiter)
        columns = {i: t for i, (a, b) in enumerate(cells) if b - a <= 60 and (t := _header_types(line[a:b]))}
        if columns and len(cells) >= 2:
            return delimiter, columns
    return None


def find_identifiers(text: str, known: dict[str, str] | None = None) -> list[Span]:
    """Every identifier in `text` with positive evidence, overlaps resolved by PRIORITY."""
    if not text:
        return []
    protected = protected_spans(text)
    found = (
        _iban_spans(text, protected) + _card_spans(text, protected) + _email_spans(text)
        + _phone_spans(text, protected) + _digit_spans(text, protected) + _plate_spans(text, protected)
        + _bare_tckn_spans(text, protected)
        + _column_spans(text, protected)
        + known_identifier_spans(text, known or {}, protected)
    )
    found.sort(key=lambda s: (PRIORITY.index(s.label), s.start))
    return resolve_overlaps(found)
