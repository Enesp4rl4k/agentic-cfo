"""A customer's contact details, validated and written the one way the product uses them.

The owner types these in by hand, so nothing is guessed: an e-mail address is checked for its syntax only (the
product cannot know whether a mailbox exists), and a phone number is reduced to the digits a `https://wa.me/<digits>`
link needs, country code first, with no plus and no spaces. The same digits are shown back to the owner as
"+90 532 ...", so what a link will use is never a surprise. A number whose country is not clear (no plus, no
leading 0 or 00, not a Turkish length) is refused with the reason, not completed.

Pure functions, no I/O. See `services/customer_contacts.py` for where they are stored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.email_address import normalize_email

MAX_EMAIL_CHARS = 254
MAX_NAME_CHARS = 120
MAX_NOTE_CHARS = 500
MIN_PHONE_DIGITS = 8
MAX_PHONE_DIGITS = 15   # E.164
TR_CODE = "90"
_EMAIL = re.compile(r"^[^@\s,;<>()\[\]\\\"]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")
_PHONE_CHARS = re.compile(r"^[\d\s().+\-/]+$")


class ContactInvalid(ValueError):
    """The value cannot be stored; `code` is what the screen words, `detail` is the plain-Turkish sentence."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def clean_email(value: str | None) -> str | None:
    """The address lower-cased and trimmed, or None when empty; `ContactInvalid` when it is not an address."""
    text = normalize_email(value or "")
    if not text:
        return None
    if len(text) > MAX_EMAIL_CHARS or not _EMAIL.match(text):
        raise ContactInvalid("email_invalid", "E-posta adresi geçerli görünmüyor; ad@alanadi.com biçiminde yazın.")
    return text


def clean_phone(value: str | None) -> str | None:
    """The number as digits with its country code ("905321234567"), or None when empty.

    A leading `+` or `00` says the country code is already there. A leading single `0` is a Turkish number
    written locally ("0532 123 45 67"), as is a ten-digit number that starts with 2, 3, 4 or 5 and has no
    prefix; both get 90. Anything else is refused: the product does not guess a country.
    """
    text = (value or "").strip()
    if not text:
        return None
    if not _PHONE_CHARS.match(text):
        raise ContactInvalid("phone_invalid", "Telefon numarasında yalnızca rakam, boşluk, +, -, ( ) kullanın.")
    digits = re.sub(r"\D", "", text)
    if text.startswith("+") or digits.startswith("00"):
        full = digits[2:] if digits.startswith("00") and not text.startswith("+") else digits
    elif digits.startswith("0") and len(digits) == 11:
        full = TR_CODE + digits[1:]
    elif len(digits) == 10 and digits[0] in "2345":
        full = TR_CODE + digits
    else:
        raise ContactInvalid(
            "phone_country",
            "Ülke kodu anlaşılamadı. Türkiye numarasını 0532 123 45 67 gibi, başka ülkeyi +49 ... gibi yazın.",
        )
    if full.startswith(TR_CODE) and len(full) != 12:
        raise ContactInvalid("phone_length", "Türkiye numarası 10 haneli olmalı (başındaki 0 ve +90 hariç).")
    if not MIN_PHONE_DIGITS <= len(full) <= MAX_PHONE_DIGITS:
        raise ContactInvalid("phone_length", "Telefon numarasının hane sayısı geçerli aralıkta değil.")
    return full


def clean_text(value: str | None, limit: int, label: str) -> str | None:
    text = " ".join((value or "").split())
    if len(text) > limit:
        raise ContactInvalid(f"{label}_long", f"En çok {limit} karakter yazılabilir.")
    return text or None


@dataclass(frozen=True)
class PhoneShown:
    """What the owner sees for a stored number: the digits a link uses and the same number spelled with its plus."""

    digits: str
    display: str


def phone_shown(digits: str | None) -> PhoneShown | None:
    if not digits:
        return None
    if digits.startswith(TR_CODE) and len(digits) == 12:
        n = digits[2:]
        return PhoneShown(digits, f"+90 {n[:3]} {n[3:6]} {n[6:8]} {n[8:]}")
    return PhoneShown(digits, f"+{digits}")
