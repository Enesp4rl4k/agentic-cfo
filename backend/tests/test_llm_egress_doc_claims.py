"""The statements of docs/kvkk/yapay-zeka-veri-akisi.md that a lawyer will rely on, tied to the code's behaviour.

Each test reads the sentence from the document AND checks the behaviour it describes, so neither can change alone:
the measured name rates, the identifier shapes that are deliberately NOT masked (and their masked counterparts),
the exact limit of the "amounts are never changed" guarantee, the number of guard mutations, and the audit error
format. Three statements of the previous version were wrong (amounts "never changed", "a bare digit run is never
an identifier", "no other code can build a client"); the first two are pinned below, the third by
`test_llm_egress_provider_helpers.py` (whose mutation count is pinned here).
"""
from __future__ import annotations

import functools
import random
import re
from pathlib import Path

import pytest

from app.platform.llm_egress.pseudonymizer import Pseudonymizer

DOC = Path(__file__).resolve().parents[2] / "docs" / "kvkk" / "yapay-zeka-veri-akisi.md"


@functools.cache
def _doc() -> str:
    return " ".join(DOC.read_text(encoding="utf-8").split())  # line breaks of the markdown do not matter


def _pct(x: float) -> str:
    return f"%{x * 100:.1f}".replace(".", ",")


@functools.cache
def _measured() -> tuple[float, float]:
    from tests.test_llm_egress_names import _measure

    return _measure(random.Random(7), 5000)


def test_the_documented_name_rates_are_the_measured_ones() -> None:
    over, under = _measured()
    doc = _doc()
    assert f"**{_pct(over)}**; adın kaçırılması **{_pct(under)}**" in doc, (over, under)
    assert f"ölçülen oran {_pct(under)}" in doc and f"kalma oranı {_pct(under)}'dir" in doc
    assert f"yanlışlıkla maskelenme oranı {_pct(over)}'dır" in doc


# (example, must it be masked?): the document's "Bilinçli olarak maskelenmeyen kimlik biçimleri" list, both sides.
NOT_MASKED_BY_DESIGN = {
    "unlabelled VKN": ("Ödeme 7291045386 numaralı firmaya", False),
    "unlabelled 16-digit card": ("İşlem 4111111111111111 onaylandı", False),
    "unlabelled plate": ("34 ABC 123 otoparkta", False),
    "compact mobile": ("Arayan 05321234567 idi", False),
    "compact mobile without 0": ("Arayan 5321234567 idi", False),
    "dotted mobile": ("Arayan 0532.123.45.67 idi", False),
    "grouped TCKN without a label": ("Numara 100 000 001 46 idi", False),
    "labelled VKN": ("VKN: 7291045386", True),
    "labelled card": ("Kart No: 4111111111111111", True),
    "printed card grouping": ("4111 1111 1111 1111 ile ödendi", True),
    "labelled plate": ("Plaka: 34 ABC 123", True),
    "+90 mobile": ("Arayan +90 532 123 45 67 idi", True),
    "spaced mobile": ("Arayan 0532 123 45 67 idi", True),
    "labelled compact mobile": ("Tel: 05321234567", True),
    "unlabelled TCKN": ("Kişi 10000000146 numaralı", True),
    "labelled grouped TCKN": ("Kimlik: 100 000 001 46", True),
    # PR #171 review: the label spellings and header-row columns that leaked, and what stays residual
    "dotted label": ("Vergi No.: 7291045386", True),
    "dotted abbreviation": ("V.K.N. 7291045386", True),
    "slash-joined labels": ("VKN/TCKN: 7291045386", True),
    "tax office before the number": ("Vergi Dairesi: Kadıköy / 7291045386", False),
    "V.D. label": ("V.D.: 7291045386", True),
    "tax office, no separator before the number": ("VD: Kadıköy 7291045386", False),
    "VD without a separator": ("VD 7291045386", False),
    "snake_case JSON key": ('{"vergi_numarasi": "7291045386"}', True),
    "identity header column": ("Firma,Vergi No,Tutar\nACME,7291045386,1500", True),
    "markdown identity column": ("| Firma | VKN | Tutar |\n|---|---|---|\n| ACME | 7291045386 | 1.500,00 |", True),
    "phone header column": ("Ad,Telefon,Tutar\nAli,05321234567,1500", True),
    "column headed only Vergi": ("Firma,Vergi,Tutar\nACME,7291045386,1500", False),
    "headerless table row": ("ACME,7291045386,1500", False),
    "grouped phone in a comma CSV before a number": ("Ad,Telefon,Tutar\nAli,0532 123 45 67,1500", False),
    "parenthesised header": ("Firma,Vergi No (VKN),Tutar\nACME,7291045386,1500", False),
    # PR "kredi anahtari": a credit word plus an explicit identity segment, value passing that type's check
    "credit key + TCKN segment": ('{"kredi_tckn": "10000000146"}', True),
    "credit key + phone segment": ('{"kredi_tel": "0532 123 45 67"}', True),
    "bare credit key + Luhn card": ('{"kredi": "4111 1111 1111 1111"}', True),
    "bare credit key + TCKN-valid number": ('{"kredi_no": "10000000146"}', False),
    "credit key + TCKN segment, failing checksum": ('{"kredi_tckn": "15000000000"}', False),
    "credit amount key": ('{"kredi_tutari": "10000000146"}', False),
}


def test_the_documented_unmasked_shapes_are_listed_in_the_document() -> None:
    doc = _doc()
    for phrase in ("etiketsiz vergi kimlik numarası (VKN)", "etiketsiz 16 haneli kart numarası", "araç plakası",
                   "`+90` öneki ya da gruplar arası boşluk/tire olmadan yazılmışsa", "(`0532.123.45.67`)",
                   "önünde kimlik etiketi", "açık bir kimlik parçası",
                   "Etiketin yazılış biçimleri", "Bu yeni kurallarda kalan risk", "`0532 123 45 67,1500`", "`ACME,7291045386,1500`"):
        assert phrase in doc, phrase


@pytest.mark.parametrize("case", sorted(NOT_MASKED_BY_DESIGN))
def test_the_documented_unmasked_shapes_behave_as_documented(case: str) -> None:
    text, masked = NOT_MASKED_BY_DESIGN[case]
    out = Pseudonymizer().mask(text)
    assert (out != text) is masked, f"{case}: {out!r}"


def test_the_amount_guarantee_is_stated_with_its_exact_limit() -> None:
    doc = _doc()
    assert "hiçbir zaman değiştirilmez; 200.000+" not in doc, "the old, unconditional claim is back"
    assert "Çıplak bir rakam dizisi hiçbir zaman kimlik sayılmaz" not in doc, "the old, contradictory claim is back"
    assert "**Güvencenin tam sınırı:**" in doc and "tutar adlı bir JSON / sözlük / `anahtar=değer` alanının değeri" in doc
    # the cue cases: never changed
    for text in ('{"amount": "10000000146"}', '{"tutar": 10000000146}', "toplam_borc=10000000146", "Net 10000000146 TL",
                 "| -10000000146 | 05.03.2024 |", '{"amountCents": "10000000146"}'):
        assert Pseudonymizer().mask(text) == text, text
    # the documented exception: no cue at all, TCKN checksum holds -> may be masked (restored exactly)
    p = Pseudonymizer()
    text = 'Açıklama: "10000000146"'
    assert "`Açıklama: \"10000000146\"`" in doc
    masked = p.mask(text)
    assert masked != text and p.restore(masked) == text
    # an identifier key is not an amount key
    assert "`credit_card_number` bir karttır" in doc


def test_the_guard_mutation_count_in_the_document_is_the_tested_one() -> None:
    from tests import test_llm_egress_provider_helpers as guard

    others = (len(guard.AGENT_MUTATIONS) - 1) + len(guard.GATEWAY_MUTATIONS) + 2  # + re-export + new-helper tests
    assert f"şimdi bu ve {others} benzer değişiklik" in _doc()
    assert f"inceleme mutasyonu ve {others} benzeri" in _doc()


def test_the_audit_error_format_in_the_document_is_the_stored_one() -> None:
    from app.platform.llm_egress.audit import safe_error

    doc = _doc()
    for code in ("TimeoutError:timeout", "APIStatusError:http_429", "RuntimeError:failed"):
        assert f"`{code}`" in doc and safe_error(code) == code
    assert "hata **iletisi saklanmaz**" in doc
    assert safe_error("ValueError: Selin Aksoy 1.234,56 TL") == "ValueError"


def test_no_reassurance_beyond_what_is_tested() -> None:
    """The residual-risk section must keep the plain statements a lawyer needs."""
    section = _doc().split("## Kalan risk (düz sözle)")[1].split("## Hangi dosya neyi sınar")[0]
    for must in ("Maskeleme bir güvence değildir", "Okunan belgede ilk kez geçen adlar olduğu gibi gider",
                 "Her zaman gidenler", "Gömmeler (embedding)", "Sağlayıcının tuttuğu veri bu çalışmanın dışındadır",
                 "Ham kip (`raw`) her şeyi gönderir", "gerçek müşteri metninde ölçülmemiştir"):
        assert must in section, must
    assert not re.search(r"(?i)\b(tamamen güvenli|hiçbir kişisel veri gitmez|garanti eder)\b", section)


def test_the_label_wins_over_a_minus_sign_as_documented() -> None:
    doc = _doc()
    assert "Eksi işareti tek başına tutar kanıtı değildir" in doc and "etiket kazanır" in doc
    for text, value in (("TC -10000000146", "10000000146"), ("Kimlik No:-10000000146", "10000000146"),
                        ('{"tckn": "-10000000146"}', "10000000146"), ("Tel:-0532 123 45 67", "5321234567"),
                        ("Vergi No:-7291045386", "7291045386")):
        assert value not in re.sub(r"\D", "", Pseudonymizer().mask(text)), text
    assert Pseudonymizer().mask("| -10000000146 | 05.03.2024 |") == "| -10000000146 | 05.03.2024 |"


def test_the_label_in_the_previous_cell_and_the_back_to_back_ibans_are_as_documented() -> None:
    doc = _doc()
    assert "önceki tablo/CSV hücresinde" in doc and "Kimlik etiketli hücrenin ardındaki eksi işaretli tam sayı" in doc
    for text, value in (("Kimlik | -10000000146 |", "10000000146"), ("| Vergi No | 7291045386 |", "7291045386"),
                        ("Tel; -0532 123 45 67;", "5321234567")):
        assert value not in re.sub(r"\D", "", Pseudonymizer().mask(text)), text
    # the three conditions the "Kalan risk" bullet names: a non-identity label, a decimal amount or a number that is no
    # identifier all stay exactly as written
    for text in ("| Hesap | -10000000146 |", "| Kimlik | -1.250,50 |", "| Kimlik | -1500 |", "| Kart | -150000 |"):
        assert Pseudonymizer().mask(text) == text, text
    first, second = "TR330006100519786457841326", "TR320010009999901234567890"
    masked = Pseudonymizer().mask(first + second)
    assert first not in masked and second not in masked and "ayraçsız yazılmış ikinci bir IBAN" in doc


def test_bracketless_codes_of_another_nonce_stay_as_documented() -> None:
    assert "bu çağrının ekini" in _doc() and "**olduğu gibi kalır**" in _doc()
    p = Pseudonymizer()
    for code in ("CO_A12_3", "ACCT_TRY_100", "PLATE_34A_1234"):
        assert p.restore(code) == code and p.restore_strict(code) == code



def test_a_bare_vergi_is_documented_as_no_identity_label_and_behaves_so() -> None:
    """Follow-up of the review of #167: "Vergi" alone heads tax-amount columns, so the integer behind it is an amount."""
    doc = _doc()
    assert "Yalnızca \"Vergi\" yazan başlık kimlik etiketi sayılmaz" in doc and "**Bedeli:**" in doc
    from app.platform.llm_egress.detectors import vkn_ok

    rng = random.Random(20261204)
    passing = sum(vkn_ok(str(rng.randint(10**9, 10**10 - 1))) for _ in range(20_000))
    assert f"20.000 örnekte {passing:,}".replace(",", ".") in doc, f"the documented share of checksum-passing integers is {passing}"
    for text in ("| Vergi | 7291045386 |", "Vergi: 7291045386", "Vergi; 7291045386;", '{"vergi": 7291045386}'):
        assert Pseudonymizer().mask(text) == text, text
    for text in ("| Vergi No | 7291045386 |", "Vergi Numarası: 7291045386", "Vergi Kimlik; 7291045386;", "VKN: 7291045386"):
        assert "7291045386" not in Pseudonymizer().mask(text), text


def test_the_documented_master_regression_count_is_the_data_sets_size() -> None:
    from tests.llm_egress_master_unmasked import MASTER_UNMASKED

    assert f"master'ın hiç dokunmadığı {len(MASTER_UNMASKED):,}".replace(",", ".") + " metin" in _doc()
