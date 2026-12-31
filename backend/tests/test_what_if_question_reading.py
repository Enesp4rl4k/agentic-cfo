"""How a what-if question in Turkish is read: amounts, percentages, people, direction. Table-driven.

The rule: a number that can be read in two ways is never guessed; the reader returns a question instead.
A dot followed by exactly three digits is a thousands dot ("1.500" is 1500), unless "bin/milyon" follows, where
"1.500 milyon" could be both and is asked. A comma followed by exactly three digits ("1,500") is asked too.
"""
from __future__ import annotations

import pytest

from app.services.nl_numbers import parse_number, read_question

AMOUNTS = [
    ("100.000 TL", 100_000), ("100000 TL", 100_000), ("100 000 TL", 100_000), ("₺100.000", 100_000),
    ("100.000₺", 100_000), ("1.500 TL", 1_500), ("1.500.000 TL", 1_500_000), ("1,500,000 TL", 1_500_000),
    ("100,50 TL", 100.5), ("100.50 TL", 100.5), ("1.234,56 TL", 1_234.56), ("1,234.56 TL", 1_234.56),
    ("0,5 milyon", 500_000), ("1,5 milyon", 1_500_000), ("1.5 milyon", 1_500_000), ("1,5 MİLYON lira", 1_500_000),
    ("1,1 milyon TL", 1_100_000), ("1,25 mn TL", 1_250_000), ("3 mn", 3_000_000), ("2 bin", 2_000),
    ("50 bin tl", 50_000), ("500K", 500_000), ("2 milyar TL", 2_000_000_000), ("1 milyon 500 bin TL", 1_500_000),
    ("2 bin 500 TL", 2_500), ("100 binlik", 100_000), ("250.000 liralık", 250_000),
]


@pytest.mark.parametrize(("text", "value"), AMOUNTS)
def test_an_amount_is_read(text, value):
    read = read_question(f"Pazarlama bütçesini ayda {text} artırırsak ne olur?")
    assert read.questions == {} and read.params.get("amount_try") == value


@pytest.mark.parametrize("text", [
    "1,500 TL",               # 1500 or 1,5
    "1.500 milyon TL", "1,500 bin TL",
    "1.2345 TL", "1.50.000 TL",
    "100 bin 200 bin TL", "100-200 bin TL", "100 bin ile 200 bin TL",
    "bir milyon 500 bin TL", "2 buçuk milyon TL", "yüz 50 bin TL",
    "3m",
    "100 bin dolar", "10.000 €", "$50.000", "5 bin EUR",
    "yıllık 1,2 milyon TL",   # the simulation takes a monthly amount
    "100 bin TL'ye",          # up TO 100 thousand, not BY it
    "-100 bin TL",
])
def test_an_ambiguous_amount_is_asked_not_guessed(text):
    read = read_question(f"Pazarlama bütçesini {text} artırırsak ne olur?")
    assert "amount_try" not in read.params, read.params
    assert read.questions["amount_try"].endswith((".", "?"))


@pytest.mark.parametrize(("text", "ratio"), [
    ("%20", 0.20), ("% 20", 0.20), ("20%", 0.20), ("yüzde 20", 0.20), ("YÜZDE 20", 0.20), ("yuzde 20", 0.20),
    ("%12,5", 0.125), ("%12.5", 0.125), ("yüzde 2,5", 0.025), ("%100", 1.0),
])
def test_a_percentage_is_read(text, ratio):
    read = read_question(f"Giderleri {text} azaltırsak?")
    assert read.questions == {} and read.params["pct"] == pytest.approx(ratio)


@pytest.mark.parametrize("text", ["%10-20", "%10 ile %20", "%80'ine", "yüzde 20'ye", "%0", "%250", "%12,500", "-%20"])
def test_an_ambiguous_percentage_is_asked(text):
    read = read_question(f"Giderleri {text} azaltırsak?")
    assert "pct" not in read.params and read.questions["pct"]


@pytest.mark.parametrize(("text", "count"), [
    ("10 kişi çıkar", -10), ("10 kişiyi işten çıkarırsak", -10), ("10 KİŞİ İŞTEN ÇIKARILIRSA", -10),
    ("10 kişi azaltırsak", -10), ("Kadroyu 5 kişi küçültürsek", -5), ("Kadroyu 5 azalt", -5),
    ("3 çalışan ayrılırsa", -3), ("-3 kişi", -3),
    ("5 mühendis işe alırsam", 5), ("5 kişi al", 5), ("5 kişi ekle", 5), ("10 yazılımcı daha alsak", 10),
    ("Satış ekibini 3 kişi büyütürsek", 3), ("5 yeni mühendis alalım", 5), ("+4 kişi", 4), ("2 bin kişi alırsak", 2000),
    ("1.500 çalışan işe alırsak", 1500), ("5 mühendis işe alırsam maliyet ne çıkar", 5),
    ("10 kişi çıkarırsak kâr artar mı", -10), ("5 mühendis işe alırsam 12 ayda ne olur", 5),
])
def test_people_carry_their_direction(text, count):
    read = read_question(f"{text}?", intent="headcount")
    assert read.questions == {} and read.params["count"] == count
    assert "amount_try" not in read.params          # "10 kişi" is not "10 k"


@pytest.mark.parametrize("text", [
    "5 kişi olursa", "5-10 kişi alırsak", "5 ila 10 kişi alırsak", "2,5 kişi alırsak", "5 kişi çıkarıp 3 kişi alsak",
    "10 kişi çıkarıp 10 kişi alsak", "Kadroyu 10 kişiye çıkarırsak", "5 kişi almazsak", "0 kişi alırsak",
])
def test_people_without_one_clear_change_are_asked(text):
    read = read_question(f"{text} ne olur?", intent="headcount")
    assert "count" not in read.params and read.questions["count"]


@pytest.mark.parametrize("text", ["Kadroyu %10 azaltırsak", "2027'de kadroyu büyütürsek"])
def test_a_percentage_or_a_year_is_not_a_number_of_people(text):
    assert "count" not in read_question(text, intent="headcount").params


@pytest.mark.parametrize(("text", "roas"), [
    ("ROAS 3", 3), ("roas: 2,5", 2.5), ("ROAS'ı 4 olursa", 4), ("3x ROAS", 3), ("2.5 roas", 2.5),
])
def test_roas_is_read_beside_an_amount(text, roas):
    read = read_question(f"Pazarlamayı ayda 100.000 TL artırırsak, {text}?")
    assert read.questions == {}
    assert (read.params["expected_roas"], read.params["amount_try"]) == (roas, 100_000)


def test_months_are_read_and_ay_inside_a_word_is_not_a_month():
    assert read_question("Nakit 3 ayda biterse?").params["months"] == 3
    assert read_question("Nakit 2,5 ay içinde biterse?").params["months"] == 2.5
    assert "months" not in read_question("5 ayrı şubede nakit biterse?").params


@pytest.mark.parametrize(("token", "scaled", "value"), [
    ("1.500", False, 1500), ("1.500", True, None), ("1,500", False, None), ("0.500", False, 0.5),
    ("1.5", False, 1.5), ("1.5", True, 1.5), ("12.345.678,90", False, 12_345_678.9), ("1.23.456", False, None),
])
def test_the_number_rule_itself(token, scaled, value):
    got = parse_number(token, scaled=scaled)
    assert (None if got is None else float(got)) == value
