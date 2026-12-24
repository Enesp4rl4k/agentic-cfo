"""What a statement row's NAME says it is: a carried-over balance, a total / closing line, or a movement.

The exact-phrase lists (`acilis_satiri.CARRY_PHRASES`, `direction._SUMMARY_LINES`) decide what may be SKIPPED. This module is
wider and decides only what is ASKED: Turkish endings ("bakiye / bakiyesi / bakiyeniz", "devir / devri / devreden"), İ/ı, capitals,
missing accents and the words around them ("Mart ayı", an account number) make the list of phrases endless, so a name is read
word by word against a closed vocabulary instead:

  * every word belongs to the vocabulary of a carried balance (or of a total) and one of them is its head word; or
  * a carried balance is named outright ("... devir bakiyesi ...") beside unknown words, and no word names a transaction.

One unknown word is enough to leave the first rule: "Devir teslim ücreti", "Devir Ltd. ödeme", "Devreden KDV" and "Toplam fatura
ödemesi" are movements. Pure functions, no I/O.
"""
from __future__ import annotations

import re
import unicodedata

from app.core.turkish import MONTHS_EN, MONTHS_TR, fold
from app.parsers.acilis_satiri import names_carry_over
from app.parsers.direction import _SUMMARY_LINES

MAX_NAME = 200      # a label is short; a longer cell is data
TAM, KISMI = "tam", "kismi"


def _set(text: str) -> frozenset[str]:
    return frozenset(text.split())


_CARRY = _set("devir devri devirden devirin devrin devrinden devreden devredilen devrolan devrolunan devren")
_BALANCE = _set("bakiye bakiyesi bakiyeden bakiyesinden bakiyenin bakiyeniz bakiyemiz bakiyeler bakiyeleri bak bky")
_OPENING = _set("acilis acilisi baslangic baslangici basi basindaki onceki gecen gecmis evvelki eski ilk")
# Words that say when, of which account or in which column; they name neither a movement nor a party.
_AROUND = _set(
    "donem donemi donemin donemden doneme doneminden donemine donemlik ay ayi ayin aydan aya ayindan yil yili yilin yildan yila yilindan "
    "gun gunu gunun gunden gune hafta haftadan sayfa sayfadan sayfaya sonraki hesap hesabi hesabin hesaptan hesabindan cari vadesiz "
    "tutar tutari toplam toplami tarih tarihi tarihli itibariyla itibariyle itibari ile ve olan no nolu numarali kalan gelen nakli nakil "
    "borc alacak tl try trl usd eur gbp"
) | {fold(m) for m in (*MONTHS_TR, *MONTHS_EN)}

# Named outright, whatever stands beside it (a company, a branch).
_CARRIED_BALANCE = re.compile(
    r"\b(?:devir|devreden|devrolan|devredilen|acilis|(?:donem|ay|yil|gun|hesap) (?:basi|baslangic)"
    r"|onceki (?:donem|ay|yil|gun)\w*(?: devir| devreden| kalan)?) bakiye(?:si|niz|miz)?\b")
# A word that starts like this names a transaction: the row says what the money was for.
_TRANSACTION = re.compile(
    r"\b(?:odeme|odendi|tahsil|eft|havale|fast|virman|transfer|ucret|komisyon|masraf|fatura|kdv|vergi|kira|maas|taksit|kredi|"
    r"pos\b|teslim|bedel|satis|alis|satin|iade|avans|cek\b|ceki|senet|prim|sgk|faiz|yatan|yatir|cekil|gonder)")

_TOTAL_HEAD = _set(
    "toplam toplami toplamlar toplamlari ozet ozeti ozetler ozetleri yekun yekunu icmal icmali total totals subtotal summary")
_TOTAL_WEAK = _set("genel donem donemi adet adedi net ara aylik gunluk haftalik yillik donemsel")
_TOTAL_AROUND = _AROUND | _BALANCE | _TOTAL_WEAK | _set(
    "gelenler giden gidenler giren girenler cikan cikanlar giris girisi girisler girisleri cikis cikisi cikislar cikislari "
    "borclar alacaklar borclu alacakli gelir gelirler gelirleri gider giderler giderleri odeme odemeler odemeleri tahsilat "
    "tahsilatlar tahsilatlari hareket hareketi hareketler hareketleri islem islemi islemler islemleri sayisi brut sonu sonucu para "
    "ekstre kapanis kapanisi guncel son "
    "debit debits credit credits grand deposits withdrawals page of amount period monthly closing balance")
_CLOSING = _set("kapanis kapanisi sonu son kalan guncel")


def sozcukler(description: str | None) -> list[str]:
    """The folded words of a name; a word with a digit in it (a date, an account number, a count) names nothing."""
    text = unicodedata.normalize("NFKC", str(description or ""))
    if len(text) > MAX_NAME:
        return []
    return [w for w in re.findall(r"[a-z0-9]+", fold(text)) if not any(c.isdigit() for c in w)]


def devir_adi(description: str | None) -> bool:
    """Whether the name reads as a balance carried from (or to) another period. True only ever leads to a question."""
    words = sozcukler(description)
    if not words:
        return False
    if names_carry_over(str(description)):
        return True
    have = set(words)
    if have <= _CARRY | _BALANCE | _OPENING | _AROUND:
        opening = have & _OPENING
        return bool(have & _CARRY or (opening and have & (_BALANCE | {"kalan"})) or opening & {"acilis", "acilisi"})
    text = " ".join(words)
    return bool(_CARRIED_BALANCE.search(text)) and not _TRANSACTION.search(text)


def toplam_adi(description: str | None) -> str | None:
    """TAM: the whole name is a total / closing-balance label ("Aylık Gelen Özeti", "Mart Ayı Toplam Çıkış", "Dönem Sonu Bakiyesi").
    KISMI: a word of one, beside others (or no name at all): not enough alone, only together with the arithmetic. None: neither."""
    words = sozcukler(description)
    if len(str(description or "")) > MAX_NAME:
        return None
    if not words:
        return KISMI
    have = set(words)
    whole = have <= _TOTAL_HEAD | _TOTAL_AROUND
    balance = bool(have & _BALANCE) and have <= _BALANCE | _AROUND | _CLOSING      # "Bakiye ödeme" is a payment
    if (whole and have & _TOTAL_HEAD) or balance or " ".join(words) in _SUMMARY_LINES:
        return TAM
    return KISMI if whole or have & (_TOTAL_HEAD | _TOTAL_WEAK) else None


def toplam_sozu_var(description: str | None) -> bool:
    """A head word of a total ("toplam", "özet", "yekûn") stands somewhere in the name."""
    return not _TOTAL_HEAD.isdisjoint(sozcukler(description))
