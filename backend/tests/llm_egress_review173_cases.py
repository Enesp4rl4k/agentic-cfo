"""The inputs of the independent review of PR #173 as fixed cases, and the generators of the property "an amount never changes".

`A` is an AMOUNT that passes the VKN checksum (about one 10-digit integer in ten does); `B` an 11-digit amount that passes the TCKN
checksum. The review found the branch masking them where master did not: the tax-office rule on running text, and the header-row
column rule once a row slid out of line with its header. Nothing here may change an amount; the LEAK cases are identities that must go.
"""
from __future__ import annotations

import random

A = "3744112455"
B = "10000000146"
V = "7291045386"
K = "5321234567"

# (text, the digits that must survive). `None`: "Ad;TCKN;Tutar" - the Tutar cell (the last) must survive, the TCKN cell may go.
AMOUNT_CASES: tuple[tuple[str, str | None], ...] = (
    # bilinçli: tutar değişmezliği için sızıntı kabul edildi (ana dalda da sızıyor): office name + bare separator + number is no VKN label
    (f"Vergi Dairesi: Kadıköy / {V}", V), (f"V.D.: Büyük Mükellefler - {V}", V),
    (f"Vergi dairesinden iade {A} TL geldi", A), (f"Vergi dairesi tahsilatı {A}", A), (f"VD tahakkuku {A}", A),
    (f"Vergi Dairesi Müdürlüğüne ödenen {A}", A), (f"vergi dairesine yatan {A}", A), (f"Vergi dairesi {A}", A),
    (f"Vergi dairesinden {A}", A), (f"VD {A}", A), (f"V.D. {A}", A), (f"Vergi Dairesi: Kadıköy / {A} TL", A),
    (f"Vergi Dairesi: Kadıköy / {A} ₺ ödendi", A), (f"Vergi Dairesi: İade / {A}", A), (f"VD: Tahakkuk / {A}", A),
    (f"Tarih;Vergi No;Tutar\n05.03.2024;{A}", A), (f"Tarih;Açıklama;Vergi No;Tutar\n05.03.2024;Kira;{A}", A),
    (f"| Tarih | Vergi No | Tutar |\n|---|---|---|\n| 05.03.2024 | {A} |", A),
    (f"Firma;VKN\nACME;{V}\nTarih;Tutar;Açıklama\n05.03.2024;{A};Kira", A),
    (f"Firma,VKN\nACME,{V}\nToplam, {A}", A), (f"Firma,VKN\nACME,{V}\nNet kâr, {A}", A),
    (f"Firma;VKN\nACME;{V}\nBugün ödenen tutar; {A}", A),
    (f'{{"telefon_faturasi": {K}}}', K), (f'{{"kart_limiti": {A}}}', A), (f'{{"iban_bakiye": {A}}}', A),
    (f'{{"vergi_tutari": {A}}}', A), (f'{{"phone_bill": {K}}}', K), (f'{{"telefon_ucreti": "{K}"}}', K),
    (f"Ad;TCKN;Tutar\nAli;{B};{B}", None), (f"Ad;TCKN;Tutar\nAli;{B};{B}\nVeli;{B};{B}", None),
    (f"Ad,TCKN,Tutar\nAli,{B},{B}", None), (f"| Ad | TCKN | Tutar |\n|---|---|---|\n| Ali | {B} | {B} |", None),
)
# (text, the identity that must be masked): leaks the review listed (they leak on master too)
LEAK_CASES: tuple[tuple[str, str], ...] = (
    (f"Vergi Numarası;Tutar\n{V};1500", V), (f"VKN|Tutar\n{V}|1500", V), (f"VKN, Tutar\n{V}, 1500", V),
    (f"Müşteri VKN;Tutar\n{V};1500", V), (f"Cari VKN\tTutar\n{V}\t1500", V), (f"vergi_no;tutar\n{V};1500", V),
    ("Kart No;Tutar\n4111 1111 1111 1111;100", "4111111111111111"), (f"Vergi No/ {V}", V), (f"Tax ID: {V}", V),
    (f"VAT No: {V}", V), (f"Ad;TCKN;Tutar\nAli;{B};1500", B),
    (f"Vergi Dairesi / No: Kadıköy / {V}", V),
)
# running text around the office label: the amount shapes of finding 1 (the amount is `{a}`)
PROSE_SHAPES: tuple[str, ...] = (
    "Vergi dairesinden iade {a} TL geldi", "Vergi dairesi tahsilatı {a}", "VD tahakkuku {a}", "Vergi Dairesi Müdürlüğüne ödenen {a}",
    "vergi dairesine yatan {a}", "Vergi dairesi {a}", "Vergi dairesinden {a}", "VD {a}", "V.D. {a}", "Vergi Dairesi: Kadıköy / {a} TL",
    "Vergi dairesi iadesi {a} TRY", "vergi dairesine {a} ödendi", "Vergi Dairesi Başkanlığı {a} ₺", "VD ödemesi: {a}",
    "Banka havalesi {a}", "Fatura toplamı {a}", "IBAN bakiyesi {a}", "Vergi borcu {a} ödendi", "KDV iadesi {a}", "Vergi No'ya yatan {a}",
)


def vkn_valid_amounts(rng: random.Random, n: int) -> list[str]:
    """`n` random 10-digit integers that pass the VKN checksum."""
    from app.platform.llm_egress.detectors import vkn_ok

    out: list[str] = []
    while len(out) < n:
        value = str(rng.randint(10**9, 10**10 - 1))
        if vkn_ok(value):
            out.append(value)
    return out


def tckn_valid_amounts(rng: random.Random, n: int) -> list[str]:
    from app.platform.llm_egress.detectors import tckn_ok

    out: list[str] = []
    while len(out) < n:
        value = str(rng.randint(10**10, 10**11 - 1))
        if tckn_ok(value):
            out.append(value)
    return out


_ID_HEADERS = ("Vergi No", "VKN", "TCKN", "TC Kimlik No", "Telefon", "IBAN", "Kart No", "Vergi Numarası", "Müşteri VKN", "Tel")
_AMOUNT_HEADERS = ("Tutar", "Borç", "Alacak", "Bakiye", "KDV", "Vergi", "Toplam", "Net", "Vergi Tutarı", "Tutar (TL)")
_TEXT_HEADERS = ("Tarih", "Açıklama", "Firma", "Cari", "Fiş No", "Not")
_PROSE = ("Toplam, {a}", "Net kâr; {a}", "Bu ay ödenen vergi, {a} TL", "Kalan borç | {a}", "Genel toplam;{a}", "Tutar: {a}, KDV dahil",
          "Ödeme yapıldı, {a}", "Bakiye\t{a}", "Vergi dairesine yatan, {a}")


def _row_text(cells: list[str], delimiter: str) -> str:
    if delimiter == "md":
        return "| " + " | ".join(cells) + " |"
    return delimiter.join(cells)


def ledger_text(rng: random.Random, amounts: list[str]) -> tuple[str, list[str]]:
    """A random ledger: one to three tables (any delimiter, a markdown one with its separator row, quoted cells holding the
    delimiter, short and long rows, a repeated header, tables back to back with or without a blank line) and sentences with a
    comma / semicolon after them. Every amount placed is returned: all of them must come out byte for byte."""
    placed: list[str] = []
    lines: list[str] = []

    def amount() -> str:
        value = rng.choice(amounts)
        placed.append(value)
        return value

    for _ in range(rng.randint(1, 3)):
        delimiter = rng.choice((";", ",", "|", "\t", "md"))
        width = rng.randint(2, 5)
        cols = [rng.choice(_ID_HEADERS) for _ in range(rng.randint(0, 2))] + [rng.choice(_AMOUNT_HEADERS)]
        cols += [rng.choice(_TEXT_HEADERS) for _ in range(width - len(cols))] if width > len(cols) else []
        rng.shuffle(cols)
        sep = " | " if delimiter == "md" else delimiter
        lines.append(_row_text(cols, delimiter))
        if delimiter == "md":
            lines.append("|" + "|".join("---" for _ in cols) + "|")
        for _ in range(rng.randint(1, 4)):
            row: list[str] = []
            for header in cols:
                if header in _AMOUNT_HEADERS:
                    row.append(amount())
                elif header in _ID_HEADERS:
                    row.append(rng.choice(("", "x", "1234", "ABC")))
                elif header == "Açıklama" and rng.random() < 0.3 and delimiter in ";,":
                    row.append(f'"Kira {delimiter} ocak"')
                else:
                    row.append(rng.choice(("05.03.2024", "ACME", "Kira", "FİŞ-12")))
            roll = rng.random()
            if roll < 0.2 and len(row) > 2:  # a short row: the amount slides into an earlier column
                del row[rng.randrange(len(row) - 1)]
            elif roll < 0.3:
                row.append("fazla")
            lines.append(_row_text(row, delimiter) if delimiter != "md" else "| " + sep.join(row) + " |")
        if rng.random() < 0.3:  # the header again in the middle
            lines.append(_row_text(cols, delimiter))
            lines.append(_row_text([amount() if h in _AMOUNT_HEADERS else "-" for h in cols], delimiter))
        if rng.random() < 0.5:
            lines.append("")
        if rng.random() < 0.5:
            lines.append(rng.choice(_PROSE).format(a=amount()))
    return "\n".join(lines), placed
