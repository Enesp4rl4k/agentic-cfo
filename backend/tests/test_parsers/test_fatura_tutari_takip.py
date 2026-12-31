"""PDF/OCR fatura tutarı: emin değilse bekler, uydurmaz (takip düzeltmeleri).

Her test, yanlış bir tutarın tam güvenle deftere gittiği bir durumdur:

1. kuruşsuz sayı miktar olabilir: "TOPLAM 1.500 12.000,00", "TOPLAM: 2.450 KG";
2. etiketler alt alta, tutarlar sonra: etiket başka bir satırdaki sayıyla eşleşiyordu;
3. para birimi tutarın önünde: "Ödenecek Tutar: USD 1.200,00";
4. devreden / önceki bakiye / sayfa toplamı fatura toplamı değildir;
5. niteleyici tutardan sonra, önceki satırda ya da çift boşlukla yazılmış olabilir;
6. "Amount Due" kalan borçtur, fatura tutarı "Total Amount"tır;
7. tahmin tutar bir tarihten ("15.03.2024" → 15,03) gelmez.
"""
from __future__ import annotations

import pytest

from app.core.row_confidence import needs_review
from app.parsers.invoice import TurkishInvoiceParser
from app.services.ocr_service import extract_invoice_fields

SELLER, BUYER = "1234567890", "9876543210"

_HEAD = f"""
FATURA
Fatura No: ABC2024000000123
Fatura Tarihi: 15.03.2024
Satıcı: Demir Yazılım A.Ş.
Vergi Kimlik No: {SELLER}
Alıcı: Global Lojistik Ltd. Şti.
Vergi No: {BUYER}
ETTN: b3d9a2f1-7c44-4e18-9a2b-5f6e1c0d8a44
"""


def _total(text: str) -> float | None:
    return extract_invoice_fields(text)["total_amount"]


def _parse(body: str):
    return TurkishInvoiceParser(own_vkn=SELLER).parse(_HEAD + body)


def _tx(body: str):
    stmt = _parse(body)
    assert len(stmt.transactions) == 1
    return stmt.transactions[0]


def _held(body: str) -> bool:
    tx = _tx(body)
    return needs_review(tx.confidence) and tx.amount_uncertain


# ── 1. kuruşsuz sayı ──────────────────────────────────────────────────────────

def test_a_quantity_before_the_total_is_not_the_total():
    assert _total("TOPLAM 1.500 12.000,00\n") == pytest.approx(12000.00)


def test_a_number_with_a_unit_is_not_money():
    assert _total("TOPLAM: 2.450 KG\n") is None
    assert _held("Çimento 2.450 KG 3,00 7.350,00\nTOPLAM: 2.450 KG\n")


def test_several_numbers_on_the_total_line_with_no_way_to_choose_are_held():
    assert _held("TOPLAM 1.500 2.000 12.000,00 13.000,00\n")


def test_a_row_of_several_amounts_after_the_label_is_held():
    """Ara toplam / KDV / genel toplam tek satırda: hangisinin tutar olduğu etiketten okunamıyor."""
    assert _held("TOPLAM 13.000,00 2.600,00 15.600,00\n")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Genel Toplam 15.600 TL", 15600.00),
        ("Genel Toplam: 1.300", 1300.00),
        ("Genel Toplam: ₺ 1.300", 1300.00),
        ("TOPLAM: 15.600,00 TL", 15600.00),
    ],
)
def test_a_whole_lira_total_is_still_read_when_nothing_else_is_on_the_line(line, expected):
    assert _total(line) == pytest.approx(expected)


def test_a_doubtful_lower_line_does_not_hold_a_clear_total():
    tx = _tx("TOPLAM: 2.450 KG\nGenel Toplam: 7.800,00 TL\n")
    assert tx.amount_cents == 780_000 and not needs_review(tx.confidence)


# ── 2. etiket ile tutar aynı satırda ──────────────────────────────────────────

COLUMNS = """
Mal Hizmet Toplam Tutarı
Hesaplanan KDV
Vergiler Dahil Toplam Tutar
Ödenecek Tutar
10.000,00
2.000,00
12.000,00
12.000,00
"""


def test_a_label_does_not_take_a_number_from_another_line():
    assert _total(COLUMNS) is None
    assert _total("Genel Toplam\nAçıklama\n10.000,00\n") is None
    assert _held(COLUMNS)


def test_the_guess_for_a_block_layout_is_not_the_subtotal():
    """Etiket bloğu + tutar bloğu: bekleyen satırın tahmini 10.000 (ara toplam) değil."""
    tx = _tx(COLUMNS)
    assert tx.amount_cents == 1_200_000 and needs_review(tx.confidence)
    fields = extract_invoice_fields("Ara Toplam\nKDV\n10.000,00\n2.000,00\n")
    assert fields["subtotal"] is None and fields["vat_amount"] is None


# ── 3. para birimi tutarın önünde ─────────────────────────────────────────────

def test_the_total_in_the_invoices_own_currency_is_taken():
    fields = extract_invoice_fields("Ödenecek Tutar: USD 1.200,00\nÖdenecek Tutar: 48.000,00 TL\n")
    assert (fields["currency"], fields["total_amount"]) == ("USD", pytest.approx(1200.00))


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Genel Toplam: $ 1.200,00", 1200.00),
        ("Genel Toplam: EUR 1.200,00", 1200.00),
        ("Genel Toplam: 1.200,00 €", 1200.00),
        ("Genel Toplam (TL): 1.200,00", 1200.00),
        ("GENEL TOPLAM (KDV DAHİL) : 1.200,00 TL", 1200.00),
        ("Total Amount: £1,200.00", 1200.00),
    ],
)
def test_a_currency_before_or_after_the_amount_is_read(line, expected):
    assert _total(line) == pytest.approx(expected)


def test_a_total_in_another_currency_than_the_invoice_is_held():
    """Belge USD diyor, tek toplam TL yazılmış: 48.000 "USD" olarak yazılmaz."""
    assert _held("Fiyatlar USD bazındadır.\nGenel Toplam: 48.000,00 TL\n")


# ── 4. ve 5. toplam olmayan satırlar ─────────────────────────────────────────

@pytest.mark.parametrize(
    "text",
    [
        "Devreden Toplam: 50.000,00",
        "Önceki Bakiye Toplam: 50.000,00",
        "Bakiye Toplam: 50.000,00",
        "Sayfa Toplamı Toplam: 50.000,00",
        "Toplam: 50.000,00 (KDV Hariç)",
        "Toplam: 50.000,00 KDV HARİÇ",
        "Genel Toplam: 50.000,00 (KDV Hariç)",
        "İskonto\nToplam: 50.000,00",
        "KDV Matrahı\nToplam: 50.000,00",
        "Ara  Toplam: 50.000,00",
        "Ara\tToplam: 50.000,00",
        "ARA   TOPLAM 50.000,00",
    ],
)
def test_these_lines_are_never_the_invoice_total(text):
    assert _total(text + "\n") is None
    assert _total(text + "\nGenel Toplam: 7.800,00 TL\n") == pytest.approx(7800.00)


def test_a_tax_inclusive_note_after_the_amount_is_fine():
    assert _total("Toplam: 12.000,00 TL (KDV Dahil)\n") == pytest.approx(12000.00)


def test_a_total_under_a_line_of_figures_is_still_a_total():
    """Önceki satır bir niteleyici değil, kendi tutarı olan bir satır."""
    assert _total("KDV (%20): 2.600,00 TL\nTOPLAM: 15.600,00 TL\n") == pytest.approx(15600.00)


# ── 6. Amount Due / Total Amount ──────────────────────────────────────────────

PART_PAID = "Total Amount: 1,200.00\nAmount Paid: 200.00\nAmount Due: 1,000.00\n"


def test_the_invoice_amount_is_the_total_not_the_balance_due():
    assert _total(PART_PAID) == pytest.approx(1200.00)
    assert _total("Amount Due: 1,000.00\nTotal Amount: 1,200.00\n") == pytest.approx(1200.00)


def test_an_invoice_showing_a_payment_is_held():
    assert _held(PART_PAID)
    assert _held("Genel Toplam: 12.000,00 TL\nÖdenen Tutar: 2.000,00 TL\nÖdenecek Tutar: 10.000,00 TL\n")


def test_amount_due_alone_is_still_a_total():
    tx = _tx("Amount Due: 1,000.00\n")
    assert tx.amount_cents == 100_000 and not needs_review(tx.confidence)


def test_withholding_is_still_booked_at_what_is_payable():
    tx = _tx(
        "Mal Hizmet Toplam Tutarı 10.000,00\nHesaplanan KDV(%20) 2.000,00\nKDV Tevkifatı 1.000,00\n"
        "Vergiler Dahil Toplam Tutar 12.000,00\nÖdenecek Tutar 11.000,00\n"
    )
    assert tx.amount_cents == 1_100_000 and not needs_review(tx.confidence)


# ── 7. tahmin tutar tarihten gelmez ───────────────────────────────────────────

def test_the_guessed_amount_is_never_a_date():
    tx = _tx("Hizmet bedeli 9,50\n")
    assert tx.amount_cents == 950 and needs_review(tx.confidence)


def test_an_invoice_with_only_dates_has_no_amount_to_guess():
    tx = _tx("Vade: 30.04.2024\n")
    assert tx.amount_cents == 0


# ── ikinci tur ────────────────────────────────────────────────────────────────
# 1. Tutarı okunamayan fatura kaybolmaz: 0 tutarla, bekleyen kayıt olarak çıkar.

UNREADABLE = [
    "GENEL TOPLAM 15600 TL\n",
    "GENEL TOPLAM 1180 TL\n",
    "Hizmet 3 adet 5.200\nKDV 2.600\n",
    "Genel Toplam: 1.180,5\n",
    "Vade: 30.04.2024\n",
    "",
]


@pytest.mark.parametrize("body", UNREADABLE)
def test_an_invoice_whose_amount_cannot_be_read_is_still_a_row(body):
    stmt = _parse(body)
    assert len(stmt.transactions) == 1
    tx = stmt.transactions[0]
    assert tx.amount_cents == 0 and tx.amount_uncertain and needs_review(tx.confidence)
    assert "[tutar]" in tx.confidence_note and "okunamadı" in tx.confidence_note
    assert any("tutar" in w.lower() for w in stmt.parse_warnings)


def test_the_unreadable_invoice_waits_and_is_never_booked_at_zero():
    from app.services.ingest.hold import row_reasons, split_uncertain
    from app.services.ingest.rows import _statement_to_transactions as to_rows

    rows = to_rows(_parse("GENEL TOPLAM 15600 TL\n"))
    assert len(rows) == 1 and rows[0]["zero_amount"] is True
    assert {"amount_zero", "amount_uncertain"} <= set(row_reasons(rows[0]))
    accepted, held = split_uncertain(rows)
    assert accepted == [] and len(held) == 1


def test_no_invoice_is_lost_from_a_multi_invoice_pdf():
    from app.parsers.invoice import InvoiceBatchParser

    text = (
        "--- Page 1 ---\nSATIŞ FATURASI\nFatura No: FTR-001\nFatura Tarihi: 10.01.2024\nGenel Toplam: 5.000,00 TL\n"
        "--- Page 2 ---\nSATIŞ FATURASI\nFatura No: FTR-002\nFatura Tarihi: 15.01.2024\nGENEL TOPLAM 15600 TL\n"
        "--- Page 3 ---\nSATIŞ FATURASI\nFatura No: FTR-003\nFatura Tarihi: 20.01.2024\nGenel Toplam: 3.200,00 TL\n"
    )
    stmt = InvoiceBatchParser(own_vkn=SELLER).parse(text)
    assert [(t.reference, t.amount_cents) for t in stmt.transactions] == [
        ("FTR-001", 500_000), ("FTR-002", 0), ("FTR-003", 320_000),
    ]
    assert stmt.transactions[1].amount_uncertain


def test_text_that_is_not_an_invoice_still_yields_nothing():
    stmt = TurkishInvoiceParser(own_vkn=SELLER).parse("Sayın yetkili, ekte belgeleri bulabilirsiniz. Saygılarımızla.")
    assert stmt.transactions == []


# 2. Etiketin hemen altındaki satır yalnız kendi tutarıysa güvenle okunur.

@pytest.mark.parametrize(
    ("body", "cents"),
    [
        ("Vergiler Dahil Toplam Tutar\n12.000,00 TL\nÖdenecek Tutar\n12.000,00 TL\n", 1_200_000),
        ("Ödenecek Tutar :\n12.000,00 TL\n", 1_200_000),
        ("Genel Toplam\n15.600 TL\n", 1_560_000),
        ("Genel Toplam\n\n₺ 15.600,00\n", 1_560_000),
        ("Mal Hizmet Toplam Tutarı\n10.000,00 TL\nVergiler Dahil Toplam Tutar\n12.000,00 TL\n", 1_200_000),
    ],
)
def test_a_label_directly_above_its_own_amount_is_read(body, cents):
    tx = _tx(body)
    assert tx.amount_cents == cents and not needs_review(tx.confidence)


@pytest.mark.parametrize(
    "body",
    [
        "Genel Toplam\n15.600\nHizmet 1 adet 15.600,00\n",       # para birimi yok: miktar olabilir
        "Genel Toplam\n3 adet 15.600,00 TL\n",                    # satır yalnız tutar değil
        "Genel Toplam\nÖdenecek Tutar\n15.600,00 TL\n12.000,00 TL\n",   # etiket bloğu
    ],
)
def test_when_the_line_below_is_not_plainly_the_amount_the_row_is_held(body):
    assert _held(body)


# 3. Yaygın etiketler ve ayraçlar.

@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Toplam Tutar: 15.600,00 TL", 15600.00),
        ("Toplam Tutar: 15.600 TL", 15600.00),
        ("Genel Toplam Tutar: 15.600,00 TL", 15600.00),
        ("Genel Toplam Tutarı 15.600,00", 15600.00),
        ("Genel Toplam TL: 1.180,00", 1180.00),
        ("Genel Toplam TL 1.180,00", 1180.00),
        ("Ödenecek Net Tutar: 11.000,00 TL", 11000.00),
        ("Genel Toplam | 15.600,00 TL", 15600.00),
        ("Ödenecek Tutar | 11.000,00", 11000.00),
    ],
)
def test_common_labels_and_separators_are_recognised(line, expected):
    assert _total(line + "\n") == pytest.approx(expected)
    tx = _tx(line + "\n")
    assert not needs_review(tx.confidence)


@pytest.mark.parametrize(
    "line",
    ["Mal Hizmet Toplam Tutarı: 10.000,00", "İskonto Toplam Tutarı: 500,00", "Hesaplanan KDV Toplam Tutarı: 2.000,00"],
)
def test_toplam_tutar_of_something_else_is_still_not_the_total(line):
    assert _total(line + "\n") is None


# 4. Sıfır ödeme bekletme nedeni değil.

def test_a_zero_payment_does_not_hold_the_invoice():
    tx = _tx("Genel Toplam: 12.000,00 TL\nÖdenen Tutar: 0,00 TL\nÖdenecek Tutar: 12.000,00 TL\n")
    assert tx.amount_cents == 1_200_000 and not needs_review(tx.confidence)
    assert _held("Genel Toplam: 12.000,00 TL\nÖdenen Tutar: 0,01 TL\nÖdenecek Tutar: 11.999,99 TL\n")


# ── üçüncü tur ────────────────────────────────────────────────────────────────
# 1. Yalın "Toplam" matrah olabilir: ardından daha büyük bir tutar ya da KDV satırı geliyorsa bekler.

@pytest.mark.parametrize(
    ("body", "cents"),
    [
        ("Toplam Tutar: 10.000,00\nKDV: 2.000,00\nKDV Dahil Tutar: 12.000,00\n", 1_200_000),
        ("TOPLAM TUTAR 10.000,00\nKDV 2.000,00\nÖDENECEK 12.000,00\n", 1_200_000),
        ("Toplam: 10.000,00\nKDV (%20): 2.000,00\nVergiler Dahil Tutar: 12.000,00 TL\n", 1_200_000),
    ],
)
def test_the_tax_inclusive_figure_is_read_from_its_own_label(body, cents):
    tx = _tx(body)
    assert tx.amount_cents == cents and not needs_review(tx.confidence)


@pytest.mark.parametrize(
    ("body", "guess"),
    [
        # sonra daha büyük bir tutar var: tahmin o
        ("Toplam Tutar: 10.000,00\nKDV: 2.000,00\nFatura Bedeli: 12.000,00\n", 1_200_000),
        ("TOPLAM 10.000,00\nYekün 12.000,00\n", 1_200_000),
        # ardından bir KDV satırı geliyor: toplam matrah olabilir
        ("TOPLAM TUTAR 10.000,00\nKDV 2.000,00\n", 1_000_000),
        ("Toplam: 10.000,00\nHesaplanan KDV (%20): 2.000,00\n", 1_000_000),
    ],
)
def test_a_bare_total_followed_by_tax_or_a_larger_amount_is_held(body, guess):
    tx = _tx(body)
    assert tx.amount_cents == guess
    assert needs_review(tx.confidence) and tx.amount_uncertain


@pytest.mark.parametrize(
    "body",
    [
        "Toplam Tutar: 15.600 TL\n",
        "Ara Toplam: 13.000,00 TL\nKDV (%20): 2.600,00 TL\nTOPLAM: 15.600,00 TL\n",
        "TOPLAM: 15.600,00 TL\nYalnız onbeşbinaltıyüz TL\nBanka: 1.250,00 TL komisyon\n",
    ],
)
def test_a_bare_total_that_closes_the_invoice_is_still_read(body):
    tx = _tx(body)
    assert tx.amount_cents == 1_560_000 and not needs_review(tx.confidence)


# 2. Etiketin altındaki tutar: kırık bloklarda başka etiketin tutarı alınmaz.

@pytest.mark.parametrize(
    "body",
    [
        "Hesaplanan KDV\nÖdenecek Tutar\n2.000,00\n",
        "Mal Hizmet Toplam Tutarı\nÖdenecek Tutar\n10.000,00\nNot: teşekkür ederiz\n",
        "Ödenecek Tutar\n10.000,00\nSayfa 1/2\n2.000,00\n12.000,00\n",
        "Hesaplanan KDV\nÖdenecek Tutar\n2.000,00\n%20 12.000,00\n",
        "Hesaplanan KDV(%20)\nGenel Toplam\n2.000,00 TL\n",
        "Genel Toplam\n10.000,00 TL\n\nSayfa 1/2\n\n12.000,00 TL\n",
    ],
)
def test_a_broken_block_is_held_not_read_from_the_line_below(body):
    assert _total(body) is None
    assert _held(body)


def test_stacked_label_amount_pairs_are_still_read():
    body = (
        "Mal Hizmet Toplam Tutarı\n10.000,00 TL\nHesaplanan KDV\n2.000,00 TL\n"
        "Vergiler Dahil Toplam Tutar\n12.000,00 TL\nÖdenecek Tutar\n12.000,00 TL\n"
    )
    tx = _tx(body)
    assert tx.amount_cents == 1_200_000 and not needs_review(tx.confidence)


# 3. " - " ayraç da olabilir eksi de: okunur ama bekler.

@pytest.mark.parametrize(
    ("line", "cents"),
    [("Toplam - 500,00", 50_000), ("Genel Toplam - 1.180,00 TL", 118_000), ("Ödenecek Tutar – 1.180,00 TL", 118_000)],
)
def test_an_amount_after_a_dash_is_read_but_held(line, cents):
    tx = _tx(line + "\n")
    assert tx.amount_cents == cents and needs_review(tx.confidence) and tx.amount_uncertain


@pytest.mark.parametrize("line", ["Genel Toplam | 1.180,00 TL", "Genel Toplam: 1.180,00 TL", "Genel Toplam 1.180,00 TL"])
def test_other_separators_are_not_affected(line):
    tx = _tx(line + "\n")
    assert tx.amount_cents == 118_000 and not needs_review(tx.confidence)
