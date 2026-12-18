"""Is this PDF a financial document? Judged from its text, not from its extension.

Every PDF used to be accepted as "Finansal belge (ekstre / fatura)" the moment it was uploaded (pilot rehearsal 6,
finding 5): a cake recipe started an analysis that ended in a question about a file with no rows. A PDF is accepted when
it carries evidence of money rows: an e-Belge attached as XML, a line with a date and an amount (a statement row), or
invoice words beside amounts. A PDF from which none of that can be read is not a financial document, and says so in one
plain sentence. A PDF that cannot be judged at all (the reader failed or timed out) is not refused here: the analysis
reads it and reports what happened.
"""
from __future__ import annotations

import os
import re
import tempfile

from app.parsers.lines import DATE_LIKE

PDF_FINANSAL_DEGIL = "Bu PDF'te okunabilen bir ekstre tablosu ya da satır yok; finansal belge olarak kabul edilmedi."

# An amount as a bank or an invoice prints it: two decimals ("1.250,00", "1,250.00", "75,50").
_TUTAR = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:[.,]\d{3})+|\d+)[.,]\d{2}(?!\d)")
_FATURA_SOZCUKLERI = re.compile(
    r"\b(fatura|e-?arşiv|e-?arsiv|makbuz|ettn|vergi\s+kimlik|vkn|tckn|kdv|mal\s+hizmet|ödenecek\s+tutar|odenecek\s+tutar|"
    r"genel\s+toplam|invoice|receipt)\b",
    re.IGNORECASE,
)


def satir_ve_tutar_var_mi(metin: str) -> bool:
    """The text has a statement row (a date and an amount on one line) or an invoice (its words and at least two amounts)."""
    tutarli = [satir for satir in metin.splitlines() if _TUTAR.search(satir)]
    if any(DATE_LIKE.search(satir) for satir in tutarli):
        return True
    return len(tutarli) >= 2 and bool(_FATURA_SOZCUKLERI.search(metin))


def pdf_finansal_kaniti(veri: bytes) -> str | None:
    """None when the PDF shows evidence of money rows (or cannot be judged); otherwise the sentence saying it has none."""
    from app.config import get_settings
    from app.services.ocr_service import extract_text_from_pdf

    kok = os.path.join(get_settings().storage_local_path, "tani-gecici")
    os.makedirs(kok, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=kok) as klasor:
        yol = os.path.join(klasor, "belge.pdf")
        with open(yol, "wb") as f:
            f.write(veri)
        sonuc = extract_text_from_pdf(yol)
    if sonuc.embedded_xml:
        return None
    if sonuc.strategy_used == "failed":
        return None
    return None if satir_ve_tutar_var_mi(sonuc.text or "") else PDF_FINANSAL_DEGIL
