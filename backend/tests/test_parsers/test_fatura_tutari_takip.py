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
    assert _total("Genel Toplam\n10.000,00\n") is None
    assert _held(COLUMNS)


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
    stmt = _parse("Vade: 30.04.2024\n")
    assert stmt.transactions == []
    assert any("amount" in w.lower() for w in stmt.parse_warnings)
