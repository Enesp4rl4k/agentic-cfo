"""Contact details are typed by hand and checked, never guessed: the phone number becomes the digits a wa.me link needs."""
from __future__ import annotations

import pytest

from app.core.contact_details import (
    ContactInvalid,
    clean_email,
    clean_phone,
    clean_text,
    phone_shown,
)


@pytest.mark.parametrize(("typed", "stored"), [
    ("  Ayse@Ornek.COM ", "ayse@ornek.com"),
    ("a.b+c@firma.com.tr", "a.b+c@firma.com.tr"),
    ("", None),
    (None, None),
    ("   ", None),
])
def test_an_email_is_trimmed_lower_cased_or_empty(typed, stored):
    assert clean_email(typed) == stored


@pytest.mark.parametrize("typed", ["ayse", "ayse@", "@ornek.com", "ayse@ornek", "a b@ornek.com", "a@b@c.com", "ayse@ornek.com, x@y.com",
                                   "<ayse@ornek.com>", "a@-ornek.com", "x" * 250 + "@ornek.com"])
def test_an_email_that_is_not_one_is_refused_with_a_reason(typed):
    with pytest.raises(ContactInvalid) as err:
        clean_email(typed)
    assert err.value.code == "email_invalid" and "ad@alanadi.com" in err.value.detail


@pytest.mark.parametrize(("typed", "digits"), [
    ("0532 123 45 67", "905321234567"),
    ("(0532) 123-45-67", "905321234567"),
    ("+90 532 123 45 67", "905321234567"),
    ("0090 532 123 45 67", "905321234567"),
    ("532 123 45 67", "905321234567"),
    ("0212 555 00 11", "902125550011"),
    ("+49 30 1234567", "49301234567"),
    ("0049 30 1234567", "49301234567"),
    ("", None),
    (None, None),
])
def test_a_phone_is_reduced_to_digits_with_the_country_code(typed, digits):
    assert clean_phone(typed) == digits


@pytest.mark.parametrize(("typed", "code"), [
    ("abc", "phone_invalid"),
    ("0532 123 45 6x", "phone_invalid"),
    ("12345", "phone_country"),            # no country, not a Turkish length: not completed
    ("1234567890", "phone_country"),       # ten digits but starts with 1
    ("05321234567890", "phone_country"),
    ("+90 532 123 45", "phone_length"),    # Turkish number too short
    ("+90 532 123 45 678", "phone_length"),
    ("+49 1", "phone_length"),
    ("+" + "1" * 16, "phone_length"),
])
def test_a_number_whose_country_or_length_is_unclear_is_refused_not_guessed(typed, code):
    with pytest.raises(ContactInvalid) as err:
        clean_phone(typed)
    assert err.value.code == code


def test_the_stored_number_is_shown_back_the_way_the_link_will_use_it():
    shown = phone_shown("905321234567")
    assert shown is not None and (shown.digits, shown.display) == ("905321234567", "+90 532 123 45 67")
    other = phone_shown("49301234567")
    assert other is not None and other.display == "+49301234567"
    assert phone_shown(None) is None and phone_shown("") is None


def test_free_text_is_squeezed_trimmed_and_limited():
    assert clean_text("  Ayşe   Hanım ", 20, "name") == "Ayşe Hanım"
    assert clean_text("   ", 20, "name") is None and clean_text(None, 20, "name") is None
    assert clean_text("x" * 20, 20, "name") == "x" * 20
    with pytest.raises(ContactInvalid) as err:
        clean_text("x" * 21, 20, "name")
    assert err.value.code == "name_long"
