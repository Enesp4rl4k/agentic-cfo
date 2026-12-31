"""PDF/OCR faturasının tutarı: yanlış rakam sessizce deftere yazılmaz.

Dört ayrı hata aynı sonuca çıkıyordu (fatura tutarı yanlış, güven yüksek):

- "1300.00" (nokta ondalık) bütün noktalar silinerek 130.000,00 okunuyordu;
  "12,300.00" ise 12,30.
- "Vergiler Dahil Toplam Tutar" (GİB e-Fatura görünümünün kendi etiketi)
  yakalanmıyor, KDV hariç ara toplam fatura tutarı oluyordu; o da yoksa metindeki
  en büyük sayı. Hiçbirinde güven düşmüyordu.
- `int(19.99 * 100)` 1998 kuruş veriyordu.
- İade faturası, VKN eşleştiğinde olağan bir satış/alış gibi bekletilmeden yazılıyordu.

Kural: tutar "toplam" etiketli bir alandan gelmediyse ya da belge iadeyse kayıt
güven eşiğinin altında kalır ve bir insanı bekler.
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


def _tx(body: str, head: str = _HEAD):
    stmt = TurkishInvoiceParser(own_vkn=SELLER).parse(head + body)
    assert len(stmt.transactions) == 1
    return stmt.transactions[0], stmt


# ── (a) ondalık ayırıcı ───────────────────────────────────────────────────────

@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("1300.00", 1300.00),        # nokta ondalık, binlik yok
        ("12,300.00", 12300.00),     # İngilizce biçim
        ("1,234,567.89", 1234567.89),
        ("7.800,00", 7800.00),       # Türkçe biçim bozulmadı
        ("5000,00", 5000.00),
        ("1.234.567,89", 1234567.89),
    ],
)
def test_total_is_read_in_either_decimal_convention(written, expected):
    fields = extract_invoice_fields(f"Genel Toplam: {written} TL")
    assert fields["total_amount"] == pytest.approx(expected)


def test_dot_decimal_total_reaches_the_ledger_unscaled():
    tx, _ = _tx("Genel Toplam: 1300.00\n")
    assert tx.amount_cents == 130_000


def test_vat_and_subtotal_use_the_same_reading():
    fields = extract_invoice_fields(
        "Ara Toplam: 1000.00\nKDV Tutarı: 200.00\nGenel Toplam: 1200.00\n"
    )
    assert fields["subtotal"] == pytest.approx(1000.00)
    assert fields["vat_amount"] == pytest.approx(200.00)
    assert fields["total_amount"] == pytest.approx(1200.00)


# ── (b) hangi alan fatura tutarıdır ───────────────────────────────────────────

GIB_LAYOUT = """
Mal Hizmet Toplam Tutarı: 5.000,00 TL
Hesaplanan KDV (%20): 1.000,00 TL
Vergiler Dahil Toplam Tutar: 6.000,00 TL
"""


def test_vergiler_dahil_toplam_tutar_is_the_invoice_total():
    fields = extract_invoice_fields(GIB_LAYOUT)
    assert fields["total_amount"] == pytest.approx(6000.00)
    tx, _ = _tx(GIB_LAYOUT)
    assert tx.amount_cents == 600_000
    assert not needs_review(tx.confidence)


def test_a_subtotal_standing_in_for_the_total_is_held():
    """Yalnız KDV hariç tutar okunabildi: bu, faturanın tutarı değildir."""
    tx, stmt = _tx("Mal Hizmet Tutarı: 5.000,00 TL\n")
    assert tx.amount_cents == 500_000
    assert needs_review(tx.confidence)
    assert tx.confidence_note
    assert any("tutar" in w.lower() for w in stmt.parse_warnings)


def test_the_largest_number_on_the_page_is_held():
    """Etiketli hiçbir tutar yok: en büyük sayı bir tahmindir."""
    tx, stmt = _tx("Yazılım hizmeti 3 ay 2.000,00 6.000,00\n")
    assert needs_review(tx.confidence)
    assert tx.confidence_note
    assert any("tutar" in w.lower() for w in stmt.parse_warnings)


def test_a_labelled_total_still_clears_the_gate():
    tx, _ = _tx("Mal Hizmet Tutarı: 100.000,00\nKDV Dahil Toplam: 120.000,00\n")
    assert tx.amount_cents == 12_000_000
    assert not needs_review(tx.confidence)
    assert not tx.confidence_note


# ── (c) kuruşa çevirme ────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    ("written", "cents"),
    [("19,99", 1999), ("1.234,57", 123_457), ("4.510,35", 451_035), ("1.001,13", 100_113)],
)
def test_cents_are_rounded_not_truncated(written, cents):
    tx, _ = _tx(f"Genel Toplam: {written} TL\n")
    assert tx.amount_cents == cents


# ── (d) iade ──────────────────────────────────────────────────────────────────

def test_a_return_invoice_is_held_even_when_the_vkn_matches():
    head = _HEAD.replace("\nFATURA\n", "\nİADE FATURASI\n")
    tx, stmt = _tx("Genel Toplam: 1.500,00 TL\n", head=head)
    assert tx.amount_cents == 150_000
    assert needs_review(tx.confidence)
    assert "iade" in tx.confidence_note.lower()
    assert any("iade" in w.lower() for w in stmt.parse_warnings)


# ── etiket önceliği: ödenecek tutar > vergiler dahil toplam > "toplam" ───────

TEVKIFATLI = """
Mal Hizmet Toplam Tutarı 10.000,00
Hesaplanan KDV(%20) 2.000,00
KDV Tevkifatı 1.000,00
Vergiler Dahil Toplam Tutar 12.000,00
Ödenecek Tutar 11.000,00
"""


def test_a_withholding_invoice_is_booked_at_what_is_payable():
    """Tevkifatlı faturada satıcıya borç ödenecek tutardır (UBL yolu: payable_amount)."""
    assert extract_invoice_fields(TEVKIFATLI)["total_amount"] == pytest.approx(11000.00)
    tx, _ = _tx(TEVKIFATLI)
    assert tx.amount_cents == 1_100_000
    assert not needs_review(tx.confidence)


def test_the_payable_amount_wins_wherever_it_is_printed():
    text = "Ödenecek Tutar: 11.000,00\nGenel Toplam: 12.000,00\nTOPLAM: 12.000,00\n"
    assert extract_invoice_fields(text)["total_amount"] == pytest.approx(11000.00)


def test_the_tax_inclusive_total_wins_over_a_bare_toplam():
    text = "TOPLAM: 99.000,00\nVergiler Dahil Toplam Tutar: 12.000,00\n"
    assert extract_invoice_fields(text)["total_amount"] == pytest.approx(12000.00)


@pytest.mark.parametrize(
    "line",
    [
        "İskonto Toplam: 50.000,00",
        "Toplam İskonto: 50.000,00",
        "İndirim Toplam: 50.000,00",
        "KDV Matrahı Toplam: 50.000,00",
        "Tevkifat Toplam: 50.000,00",
        "Hesaplanan KDV Toplam: 50.000,00",
        "Ara Toplam: 50.000,00",
    ],
)
def test_a_discount_or_tax_line_is_never_the_invoice_total(line):
    assert extract_invoice_fields(f"{line}\nGenel Toplam: 7.800,00\n")["total_amount"] == pytest.approx(7800.00)
    assert extract_invoice_fields(f"{line}\nTOPLAM: 7.800,00\n")["total_amount"] == pytest.approx(7800.00)
    assert extract_invoice_fields(f"{line}\n")["total_amount"] is None


def test_two_different_totals_under_one_label_are_held():
    """Aynı etiket iki ayrı tutarla: hangisinin fatura tutarı olduğu bilinmiyor."""
    tx, stmt = _tx("Genel Toplam: 5.000,00\nGenel Toplam: 8.000,00\n")
    assert needs_review(tx.confidence) and tx.amount_uncertain
    assert any("tutar" in w.lower() for w in stmt.parse_warnings)


def test_the_same_total_printed_twice_is_one_total():
    tx, _ = _tx("Genel Toplam: 5.000,00\nGenel Toplam: 5.000,00 TL\n")
    assert tx.amount_cents == 500_000 and not needs_review(tx.confidence)


# ── kuruşsuz toplam ───────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Genel Toplam 15.600 TL", 15600.00),
        ("Genel Toplam: 1.300", 1300.00),
        ("Genel Toplam: 1.234.567 TL", 1234567.00),
        ("Genel Toplam: 15.600,5", None),      # tek ondalık: okunamadı, kesilip 15,60 yapılmaz
        ("Genel Toplam: 1.234,567", None),     # üç ondalık: kesilip 1.234,56 yapılmaz
    ],
)
def test_a_total_is_never_cut_short(written, expected):
    got = extract_invoice_fields(written)["total_amount"]
    assert got is None if expected is None else got == pytest.approx(expected)


def test_a_total_without_kurus_reaches_the_ledger_whole():
    tx, _ = _tx("Genel Toplam 15.600 TL\n")
    assert tx.amount_cents == 1_560_000


# ── bekletme nedeni doğru etiketle ────────────────────────────────────────────

def _row(body: str, head: str = _HEAD, own: str = SELLER) -> dict:
    from app.services.ingest.rows import _statement_to_transactions as to_rows

    return to_rows(TurkishInvoiceParser(own_vkn=own).parse(head + body))[0]


def test_an_uncertain_amount_is_held_as_an_amount_not_as_a_direction():
    from app.services.ingest.hold import row_reasons

    row = _row("Mal Hizmet Tutarı: 5.000,00 TL\n")
    assert "amount_uncertain" in row_reasons(row)
    assert "[tutar]" in row["raw_text"] and "[yön]" not in row["raw_text"]


def test_a_return_is_labelled_as_a_return():
    head = _HEAD.replace("\nFATURA\n", "\nİADE FATURASI\n")
    row = _row("Genel Toplam: 1.500,00 TL\n", head=head)
    assert "[iade]" in row["raw_text"] and "[yön]" not in row["raw_text"]


def test_a_guessed_direction_keeps_its_label():
    row = _row("Genel Toplam: 1.500,00 TL\n", own="")
    assert "[yön]" in row["raw_text"] and "[tutar]" not in row["raw_text"]
