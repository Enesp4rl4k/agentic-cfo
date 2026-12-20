"""The column names of a statement (folded, see `direction.norm_header`): which role each plays.

Kept apart from `direction` (its size); `direction` imports and re-exports them.
"""
from __future__ import annotations

_DEBIT = frozenset({
    "borc", "borc tutari", "borc tutar", "borclu", "cikan", "cikan tutar", "cikan tutari", "giden", "giden tutar",
    "odeme", "odemeler", "odeme tutari", "cikis", "cikis tutari", "para cikisi", "gider", "borc miktari",
    "debit", "debit amount", "debits", "withdrawal", "withdrawals", "dr",
})
_CREDIT = frozenset({
    "alacak", "alacak tutari", "alacak tutar", "alacakli", "giren", "giren tutar", "giren tutari", "gelen", "gelen tutar",
    "tahsilat", "tahsilatlar", "tahsilat tutari", "giris", "giris tutari", "para girisi", "gelir", "alacak miktari",
    "credit", "credit amount", "credits", "deposit", "deposits", "cr",
})
_AMOUNT = frozenset({"tutar", "amount", "islem tutari", "hareket tutari", "miktar", "tutar tl", "tutari", "islem miktari"})
BALANCE_ALIASES = frozenset({"bakiye", "balance", "kalan bakiye", "hesap bakiyesi", "running balance", "bakiye tutari",
                             "guncel bakiye", "islem sonrasi bakiye", "hareket sonrasi bakiye"})
_DIRECTION = frozenset({
    "b a", "a b", "borc alacak", "alacak borc", "d c", "c d", "dc", "islem tipi", "islem turu", "hareket tipi",
    "hareket turu", "tur", "tip", "type", "borc alacak durumu", "yon", "islem yonu", "hareket yonu",
})
_DATE = frozenset({"tarih", "date", "islem tarihi", "transaction date", "valor"})
_DESCRIPTION = frozenset({"aciklama", "description", "detay", "islem aciklamasi", "aciklama detayi"})
