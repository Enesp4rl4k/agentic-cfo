"""PR #173: a key is an identifier label only if the WHOLE key is made of identifier words.

`VKN-Kasa: A` / `VKNKasa: A` / `Tel-Kasa: A` carry a field word next to the identifier word: the number may be an amount, so the
outcome is master's (untouched). `VKN: V`, `VKN No: V`, `VKN/TCKN: V`, `V.K.N.: V` (and JSON keys such as `customer_vkn`) stay masked."""
from __future__ import annotations

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

A = "3744112455"  # passes the VKN checksum: an amount here
V = "7291045386"
T = "5321234567"


@pytest.mark.parametrize("text", (
    f"VKN-Kasa: {A}", f"VKNKasa: {A}", f"VKN-Kadıköy: {A}", f"VKN-Sermaye:{A}", f"vkn_satis: {A}", f"VKN-Ocak={A}",
    f"Tel-Kasa: {T}", f"Telefon-Kasa={T}", f"tel_kasa: {T}", f"Tel-Kasa: {T} TL", f'{{"vkn_kasa": {A}}}', f'{{"tel_kasa": "{T}"}}',
    f"Ödeme kaydı; VKN-Kasa: {A} ile eşleşti.", f"VKN-Kadıköy-Kasa: {A}",
))
def test_a_key_with_another_word_is_not_an_identifier_label(text: str) -> None:
    assert Pseudonymizer().mask(text) == text, text


@pytest.mark.parametrize("text, value", (
    (f"VKN: {V}", V), (f"VKN No: {V}", V), (f"VKN/TCKN: {V}", V), (f"V.K.N.: {V}", V), (f"Vergi Kimlik No: {V}", V),
    (f"VKN / {V}", V), (f"Vergi No/ {V}", V), (f'{{"customer_vkn": "{V}"}}', V), (f'{{"musteriVkn": "{V}"}}', V),
    (f'{{"buyer_tax_id": "{V}"}}', V), (f'{{"contactPhone": "{T}"}}', T), (f'{{"phone_number": "{T}"}}', T),
    (f"tel: {T}", T), (f"Tel: {T}", T), (f"vergi_numarasi={V}", V), (f"Kasa-VKN: {V}", V),
))
def test_a_key_made_of_identifier_words_is_still_masked(text: str, value: str) -> None:
    assert value not in Pseudonymizer().mask(text), text
