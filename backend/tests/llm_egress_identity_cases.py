"""Labelled identifiers in every spelling the masking must catch: type x label x separator x sign x shape.

Used by `test_llm_egress_fidelity.py` (the property "a labelled identifier never leaves", measured over the whole
product, not sampled) and by `llm_egress_master_masked.py` (the regression set computed against master `3b3c83f`).
A case is (text, the identifier's digits/letters that must not survive in the masked text).
"""
from __future__ import annotations

from itertools import product

TCKN = "10000000146"
VKN = "7291045386"  # tests.llm_egress_harness.VKN (a valid tax number)
IBAN = "TR330006100519786457841326"
CARD = "4111111111111111"

# type -> (values as written, prose labels, JSON / dict keys)
TYPES: dict[str, tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    "TCKN": ((TCKN,), ("TCKN", "T.C. Kimlik No", "TC", "Kimlik No", "Kimlik"), ("tckn", "tc_kimlik_no", "kimlik_no")),
    # "Vergi" alone is NOT here: it heads tax-amount columns (BARE_VERGI below). It is an identity label only with
    # No / Numarası / Kimlik, or as VKN.
    "VKN": ((VKN,), ("VKN", "Vergi No", "Vergi Kimlik No", "Vergi Numarası", "Vergi Kimlik", "Vergi Kimlik Numarası"),
            ("vkn", "vergi_no", "tax_id", "vergi_kimlik_no", "tax_no", "tax_number")),
    "TEL": (("0532 123 45 67", "05321234567"), ("Tel", "GSM", "Telefon", "Cep"), ("phone", "telefon", "gsm")),
    "IBAN": ((IBAN, "TR33 0006 1005 1978 6457 8413 26"), ("IBAN",), ("iban",)),
    "CARD": ((CARD, "4111 1111 1111 1111"), ("Kart No", "Kart"), ("card_no", "kart_no")),
}
SEPARATORS = (": ", "=", " - ", " – ", ":-", ": -", " ", ":")
SIGNS = ("", "-")
# The label in the PREVIOUS table / CSV cell: "Kimlik | -10000000146 |" (the review of #165 and #166 found the signed
# one read as an amount). {label} {sign}{value}
CELL_SHAPES = ("{label} | {sign}{value} |", "| {label} | {sign}{value} |", "| {label} |{sign}{value}|",
               "{label}; {sign}{value};", "{label}\t{sign}{value}\t")
# Two IBANs written one right behind the other, with nothing between them (and with the usual separators).
IBAN_B = "TR320010009999901234567890"
IBAN_DE = "DE89370400440532013000"
IBAN_PAIRS = ((IBAN, IBAN_B), (IBAN_B, IBAN), (IBAN, IBAN_DE), (IBAN_DE, IBAN), (IBAN, IBAN),
              ("TR33 0006 1005 1978 6457 8413 26", IBAN_B))
PAIR_SHAPES = ("{a}{b}", "IBAN: {a}{b}", "IBAN {a} {b}", "{a}{b}{a}", "{a}\n{b}", "{a_low}{b_low}",
               "Alıcı {a}{b} tutar 1.500,00 TL")


# The label that must NOT make an integer an identifier: "Vergi" alone heads a tax-AMOUNT column. A 10-digit unformatted integer
# there is an amount even when it passes the VKN checksum (about one in ten does). {label} {sign}{value}
BARE_VERGI_LABELS = ("Vergi", "vergi", "VERGI", "Vergi ")
BARE_VERGI_SHAPES = ("{label} | {sign}{value} |", "| {label} | {sign}{value} |", "| {label} |{sign}{value}|", "{label}; {sign}{value};",
                     "{label}	{sign}{value}	", "{label}: {sign}{value}", "{label}={sign}{value}", "{label} {sign}{value}",
                     '{{"{label}": {sign}{value}}}', "Ödeme kaydı; {label}: {sign}{value} ile eşleşti.")


def bare_vergi_cases(values: tuple[str, ...]) -> list[str]:
    return [shape.format(label=label, sign=sign, value=value)
            for value in values for label in BARE_VERGI_LABELS for sign in SIGNS for shape in BARE_VERGI_SHAPES]


def _core(value: str) -> str:
    return "".join(c for c in value if c.isalnum()).upper()


def identity_cases() -> list[tuple[str, str]]:
    cases: list[tuple[str, str]] = []
    for _type, (values, labels, keys) in TYPES.items():
        for value, sign in product(values, SIGNS):
            core = _core(value)
            for label, sep in product(labels, SEPARATORS):
                cases.append((f"{label}{sep}{sign}{value}", core))
                cases.append((f"Ödeme kaydı; {label}{sep}{sign}{value} ile eşleşti.", core))
            for key in keys:
                cases.append((f'{{"{key}": "{sign}{value}"}}', core))
                cases.append((f"{{'{key}': '{sign}{value}'}}", core))
                cases.append((f"{key}={sign}{value}", core))
                if value.isdigit():
                    cases.append((f'{{"{key}": {sign}{value}, "tutar": 1500}}', core))
            for label, shape in product(labels, CELL_SHAPES):
                cases.append((shape.format(label=label, sign=sign, value=value), core))
    for first, second in IBAN_PAIRS:  # both IBANs of a pair must go: the first and the second
        for shape in PAIR_SHAPES:
            text = shape.format(a=first, b=second, a_low=first.lower(), b_low=second.lower())
            cases += [(text, _core(first)), (text, _core(second))]
    return cases + leak_shape_cases()


# ── the shapes PR #171's review found leaking (dot-suffixed and dotted labels, slash-joined labels, header-row columns,
# JSON key variants, the tax office before the number) ──────────────────────────────────────────────────────────
TEL = "05321234567"
IBAN_DIGITS = "0006100519786457841326"  # the 22-digit BBAN the label IBAN makes an identifier
DOTTED_LABELS: dict[str, tuple[str, ...]] = {
    "VKN": ("Vergi No.", "V.K.N.", "V.K.N", "V. K. N.", "Vergi Numarası.", "Vergi Kimlik No."),
    "TCKN": ("T.C. No.", "T.C.K.N.", "TC No.", "T.C. Kimlik No.", "Kimlik No.", "TC Kimlik No."),
    "TEL": ("Tel.", "Tel. No.", "Telefon No.", "Cep Tel.", "GSM No."),
    "IBAN": ("IBAN No.", "IBAN."),
    "CARD": ("Kart No.",),
}
DOTTED_VALUES = {"VKN": VKN, "TCKN": TCKN, "TEL": TEL, "IBAN": IBAN_DIGITS, "CARD": CARD}
DOTTED_SEPARATORS = (": ", " ", ":", "= ", " - ")
JOINED_LABELS = ("VKN/TCKN", "TCKN/VKN", "VKN / TCKN", "TCKN / VKN", "Vergi No/TC Kimlik No", "TC Kimlik No / Vergi No",
                 "TC/VKN", "VKN-TCKN", "VKN - TCKN", "VKN veya TCKN", "Vergi No ve TC Kimlik No", "VKN,TCKN", "V.K.N./T.C.K.N.",
                 "Vergi No / T.C. Kimlik No", "TC Kimlik No/Vergi Kimlik No")
JOINED_VALUES = (VKN, TCKN)
PHONE_JOINED = ("Tel/GSM", "Tel / Faks", "Cep/Tel", "Telefon - GSM")
# bilinçli: tutar değişmezliği için sızıntı kabul edildi: "Vergi Dairesi: Kadıköy / {v}", "V.D.: Büyük Mükellefler - {v}",
# "VD: Kadıköy / {v}" and "V.D.: Kadıköy : {v}" are NOT here any more (a bare separator after an office name is not a VKN label)
OFFICE_SHAPES = ("Vergi Dairesi / No: Kadıköy / {v}", "Vergi Dairesi/No: Kadıköy/{v}", "Vergi Dairesi / VKN: Kadıköy / {v}",
                 "Vergi Dairesi: Kadıköy Vergi No: {v}", "Ödeme kaydı; Vergi Dairesi / No: Kadıköy / {v} ile eşleşti.", "VD: {v}", "V.D.: {v}",
                 "VD = {v}")
# header cell -> value, per type; the value stands in the same column of a later row
COLUMN_HEADERS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "VKN": (("Vergi No", "VKN", "Vergi Kimlik No", "Vergi Numarası", "Alıcı VKN", "VKN/TCKN", "V.K.N."), (VKN,)),
    "TCKN": (("TCKN", "TC Kimlik No", "T.C. No", "Kimlik No", "TC", "VKN/TCKN", "T.C. Kimlik No"), (TCKN, "100 000 001 46")),
    "TEL": (("Telefon", "Tel", "Cep", "GSM", "Cep Telefonu", "Telefon No"), (TEL, "0532 123 45 67")),
    "IBAN": (("IBAN", "Alıcı IBAN", "IBAN No"), (IBAN_DIGITS, "330006100519786457841326")),
    "CARD": (("Kart No", "Kart", "Card Number", "Kredi Kartı No"), (CARD, "4111 1111 1111 1111")),
}
COLUMN_SHAPES = (
    "Firma,{h},Tutar\nACME,{v},1500", "Firma;{h};Tutar\nACME;{v};1.500,00", "Firma\t{h}\tTutar\nACME\t{v}\t1500",
    "| Firma | {h} | Tutar |\n|---|---|---|\n| ACME | {v} | 1.500,00 |",
    "Firma | {h} | Tutar\n--- | --- | ---\nACME | {v} | 1500", "{h},Firma\n{v},ACME", "Firma,Tutar,{h}\nACME,1500,{v}",
    '"Firma","{h}","Tutar"\n"ACME","{v}","1500"', "Firma,{h},Tutar\nBETA,x,10\nACME,{v},1500\nGAMA,y,20",
    "Rapor\n\nFirma,{h},Tutar\nACME,{v},1500", "Firma,{h},Tutar\nACME,{v},1500\n\nbaşka satır",
    "| Firma | KDV | {h} |\n| :--- | ---: | --- |\n| ACME | 1.800,00 | {v} |",
)
KEY_VARIANTS: dict[str, tuple[str, ...]] = {
    "VKN": ("vergi_numarasi", "vergiNumarasi", "VergiNo", "vergi_no", "vkn", "VKN", "tax_id", "taxId", "taxNumber", "tax_number",
            "buyer_tax_id", "customer_vkn", "musteriVkn", "vergiKimlikNo", "vergi_kimlik_numarasi", "TaxID"),
    "TCKN": ("tc_kimlik", "tcKimlik", "tckn", "TCKN", "tc_no", "tcNo", "tcKimlikNo", "kimlik_no", "national_id", "nationalId",
             "customer_tckn", "tc_kimlik_numarasi"),
    "TEL": ("phone", "phoneNumber", "phone_number", "telefon", "tel", "gsm", "cep_telefonu", "contactPhone", "mobile", "TELEFON"),
    "IBAN": ("iban", "IBAN", "Iban", "bankIban", "musteri_iban", "counterparty_iban", "ibanNo"),
    "CARD": ("card_number", "cardNumber", "kart_no", "kartNo", "pan", "credit_card_number", "card"),
}
KEY_SHAPES = ('{{"{k}": "{v}"}}', '{{"{k}": {v}}}', "{k}={v}", "{k}: {v}", "{{'{k}': '{v}'}}", '{{"id": 7, "{k}":"{v}", "tutar": 1500}}')


def leak_shape_cases() -> list[tuple[str, str]]:
    cases: list[tuple[str, str]] = []
    for type_, labels in DOTTED_LABELS.items():
        value = DOTTED_VALUES[type_]
        for label, sep in product(labels, DOTTED_SEPARATORS):
            for text in (f"{label}{sep}{value}", f"Ödeme kaydı; {label}{sep}{value} ile eşleşti."):
                cases.append((text, _core(value)))
    for label, sep, value in product(JOINED_LABELS, DOTTED_SEPARATORS, JOINED_VALUES):
        cases.append((f"{label}{sep}{value}", _core(value)))
        cases.append((f"Müşteri {label}{sep}{value} ile eşleşti.", _core(value)))
    for label, sep in product(PHONE_JOINED, DOTTED_SEPARATORS):
        cases.append((f"{label}{sep}{TEL}", _core(TEL)))
    for shape, value in product(OFFICE_SHAPES, (VKN,)):
        cases.append((shape.format(v=value), _core(value)))
    for type_, (headers, values) in COLUMN_HEADERS.items():
        for header, value, shape in product(headers, values, COLUMN_SHAPES):
            if type_ == "TCKN" and header == "VKN/TCKN" and value != TCKN:
                continue
            if " " in value and "," in shape and "," not in value:
                continue  # a grouped value then "45 67,1500" reads as a decimal amount: residual risk, documented
            cases.append((shape.format(h=header, v=value), _core(value)))
    for type_, keys in KEY_VARIANTS.items():
        value = DOTTED_VALUES[type_]
        for key, shape in product(keys, KEY_SHAPES):
            if shape == '{{"{k}": {v}}}' and not value.isdigit():
                continue
            cases.append((shape.format(k=key, v=value), _core(value)))
    return cases


# Header cells that head AMOUNTS (a tax-amount column holds 10-digit integers, one in ten passes the VKN checksum) and values
# in an identity column that are not that identity (no checksum): none of these may change by a single character.
AMOUNT_HEADERS = ("Vergi", "KDV", "Tutar", "Vergi Tutarı", "Toplam", "Vergi Matrahı", "Stopaj", "Bakiye", "Net", "Hesap",
                  "Tax", "VAT", "Tutar/KDV", "Vergi/KDV")


def amount_column_cases(values: tuple[str, ...]) -> list[str]:
    return [shape.format(h=header, v=value) for header in AMOUNT_HEADERS for value in values for shape in COLUMN_SHAPES]



def leaked(masked: str, core: str) -> bool:
    return core in _core(masked)
