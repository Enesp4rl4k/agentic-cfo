"""Keys that hold BOTH an amount word of the ambiguous kind (`kredi`, `credit`, `debit`) and an identity segment.

`kredi_tutari`, `krediLimiti`, `credit_amount` hold amounts: masking must never alter an amount or a date (the hard invariant of the egress
layer: in real doubt, leak an identity rather than mask an amount). But `kredi_tckn`, `kredi_basvuru_tckn`, `kredi_tel`, `credit_customer_tckn`,
`kredi-kimlik` name an identity of a credit customer, and a bare `kredi` / `kredi_no` holds a credit card number as often as an amount.

The decision (narrow, PR "kredi anahtari"): when the key has one of those three words AND an EXPLICIT identity segment (tckn, tc, tcno, kimlik, vkn,
vergi no, tel, telefon, gsm, kart, card, iban), the identity segment wins; but the VALUE must also pass the check of the type that segment NAMES (tckn/tc/kimlik: TCKN checksum; vkn/
vergi no: VKN checksum; tel/telefon/gsm: phone shape; kart/card: Luhn + issuer prefix) and no other: a Luhn-valid number under `kredi_tckn` stays an
amount. Segments are matched as WHOLE words only (`vergi` + `noksani`, `telafi`, `tcmb` are not identity segments); a signed or thousands-grouped number (`4 576 821 276 420`) is never an identifier. A bare `kredi` / `kredi_no` key (no identity segment) takes a Luhn-valid card number
only. Any OTHER amount word in the key (`kredi_tutari`, `kredi_tckn_limiti`, `credit_total_tel`) keeps the key an amount. A digits-only IBAN
under such a key is NOT taken (no checksum-free 22-digit form may be guessed there); an IBAN with its country letters is masked anywhere.
"""
from __future__ import annotations

import re
from itertools import pairwise

from app.platform.llm_egress.figures import AMOUNT_KEY_WORDS, _key_words, has_strong_amount_word

CREDIT_WORDS = frozenset({"credit", "debit", "kredi"})
_CARD_WORDS = frozenset({"card", "kart", "karti"})
_VERGI_NO = frozenset({"no", "nr", "numara", "numarasi"})
_GENERIC = frozenset({"no", "nr", "num", "number", "numara", "numarasi", "id"})
# `credit_vat_number` keeps its tax-number reading; every other (kdv included) amount word blocks, and so do the words of a credit's own numbers (interest, rate, score, term)
_BLOCKING = (AMOUNT_KEY_WORDS - {"vat"}) | frozenset({
    "faiz", "faizi", "oran", "orani", "rate", "interest", "puan", "skor", "score", "vade", "term", "yuzde", "percent", "pct", "ay", "month", "months",
})


def credit_key_types(key: str) -> set[str]:
    """Identifier types a key with an ambiguous credit word may hold; empty when the key is plainly an amount (or not such a key)."""
    ordered = _key_words(key)
    if not any(w in CREDIT_WORDS and ordered[i + 1:i + 2] not in (["card"], ["kart"], ["karti"]) for i, w in enumerate(ordered)):
        return set()
    rest = [w for w in ordered if w not in CREDIT_WORDS]
    if has_strong_amount_word(rest) or set(rest) & _BLOCKING or set(rest) & {"dairesi", "daire"}:
        return set()
    # WHOLE segments only (never a substring of a longer word: `vergi` + `noksani`, `telafi`, `tcmb` are not identity segments), and the
    # value is later checked ONLY against the type its own segment names; CARD only for a card segment or a bare key.
    words = set(rest)
    types: set[str] = set()
    if words & {"tckn", "tc", "tcno", "kimlik"}:
        types.add("TCKN")
    if words & {"vkn", "vkno", "vergino"} or any(a == "vergi" and b in _VERGI_NO for a, b in pairwise(rest)):
        types.add("VKN")
    if words & {"tel", "telefon", "gsm"}:
        types.add("TEL")
    if words & _CARD_WORDS or (not types and words <= _GENERIC):  # a card segment, or a bare `kredi` / `kredi_no`
        types.add("CARD")
    return types


def credit_key_before(before: str) -> bool:
    """`before` ends with such a key. A currency after its value still makes the value an amount (`kredi_tel: 5321234567 TL`)."""
    from app.platform.llm_egress.figures import _KEY_BEFORE

    m = _KEY_BEFORE.search(before)
    return bool(m and credit_key_types(m.group("key")))


def value_is_identity(before: str, text: str, start: int) -> bool:
    """The value at `start` follows such a key AND passes the shape / checksum of one of the key's types."""
    from app.platform.llm_egress.detectors import _DIGITS_CAND, _classify
    from app.platform.llm_egress.figures import _GROUPED, _KEY_BEFORE

    m = _KEY_BEFORE.search(before)
    types = credit_key_types(m.group("key")) if m else set()
    if not types:
        return False
    if text[start:start + 1] in ("+", "-", "−") or _GROUPED.match(text, start):  # a signed or thousands-grouped number is an amount
        return False
    cand = _DIGITS_CAND.match(text, start)
    if cand is None:
        return False
    ends = [start + g.end() for g in re.finditer(r"\d+", cand.group(0))]
    return any(_classify(text[start:end], sorted(types), start, end) is not None for end in reversed(ends))
