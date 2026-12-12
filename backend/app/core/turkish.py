"""Türkçe metni işaretlerinden arındırma — eşleştirme için.

Turkish text arrives without its diacritics far more often than with them. ERP
exports, bank statements and older accounting systems write "maas odemesi",
"dogalgaz faturasi", "kira odemesi" — and a keyword list spelled "maaş",
"doğalgaz", "kira" matches the third and misses the first two.

That is not a cosmetic loss: a payroll line that fails to match `salary` lands
in `other_expense`, and every report that groups by category is quietly wrong
about where the money went.

Fold both sides before comparing. Never fold for display: the company's name is
"Yıldız Tekstil", not "Yildiz Tekstil".
"""
from __future__ import annotations

# Both cases, and the combining dot that `"İ".lower()` leaves behind.
_FOLD = str.maketrans({
    "ı": "i", "İ": "i", "I": "i",
    "ğ": "g", "Ğ": "g",
    "ş": "s", "Ş": "s",
    "ö": "o", "Ö": "o",
    "ü": "u", "Ü": "u",
    "ç": "c", "Ç": "c",
    "â": "a", "Â": "a", "î": "i", "Î": "i", "û": "u", "Û": "u",  # kâr, hâlâ
    "̇": "",
})


def fold(text: str | None) -> str:
    """Lower-case and strip Turkish diacritics, for matching only.

    `"İ".lower()` is `i` followed by U+0307 (combining dot above), so the
    lowering happens first and the combining mark is folded away after.
    """
    return (text or "").lower().translate(_FOLD)


def contains(haystack: str | None, needle: str) -> bool:
    """Does `haystack` contain `needle`, ignoring case and Turkish diacritics?"""
    return fold(needle) in fold(haystack)


MONTHS_TR = (
    "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)
MONTHS_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def lower_first(text: str) -> str:
    """Lower-case the first letter of a sentence that continues another sentence, for display.

    Turkish aware: "İ" becomes "i" and "I" becomes "ı" (plain `.lower()` makes "İ" into "i" plus a
    combining dot). A first word that is an acronym, a currency code or a number ("SGK", "TRY",
    "KDV", "2 kayıt") is left as it is, and only the first letter changes: the rest of the sentence
    keeps its capitals ("Vergi ve SGK yükümlülükleri" becomes "vergi ve SGK yükümlülükleri")."""
    if not text:
        return text
    words = text.split(maxsplit=1)
    first_word = words[0] if words else ""
    if any(ch.isdigit() for ch in first_word) or sum(ch.isupper() for ch in first_word) >= 2:
        return text
    head = {"I": "ı", "İ": "i"}.get(text[0]) or text[0].lower()
    return head + text[1:]


def long_date(value: object, locale: str = "tr") -> str:
    """A date in words: "25 Kasım 2026" (Turkish) or "25 November 2026". Accepts a date or an ISO string."""
    from datetime import date as _date

    d = value if isinstance(value, _date) else _date.fromisoformat(str(value)[:10])
    months = MONTHS_EN if locale == "en" else MONTHS_TR
    return f"{d.day} {months[d.month - 1]} {d.year}"
