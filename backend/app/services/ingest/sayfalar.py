"""Bir çalışma kitabının birden çok ekstre sayfası: para birimi sayfanın KENDİSİNDEN, tekrar sayfa hesap kimliği ve yönle.

`rows._tablo_ekstresi` her sayfayı ayrı okur; bu modül sayfalar arası kararı verir (hiçbir şey sessizce birleşmez).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.services.ingest.dosya_sinyalleri import metindeki_para, para_degeri_mi, para_jetonsuz
from app.services.ingest.okuma import ReadLedger
from app.services.ingest.para_beyani import baslik_beyani, disaridaki_anmalar
from app.services.ingest.table import bos

CELISKILI = "çelişkili"


_TARIH_GIBI = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")


def _tarihli(row: list[Any]) -> bool:
    return any(isinstance(c, (date, datetime)) or (isinstance(c, str) and _TARIH_GIBI.fullmatch(c.strip().split(" ")[0]))
               for c in row if not bos(c))


def _son_hareket(tablo: Any) -> int:
    """Index of the last row of the table that carries a date (a movement); -1 when none does."""
    return max((k for k, row in enumerate(tablo.satirlar) if _tarihli(row)), default=-1)


def _baslik_beyanlari(tablo: Any) -> set[str]:
    """The currencies the header lines STATE (`para_beyani.baslik_beyani`, strict); a looser mention is only the guard's business."""
    return {kod for satir in tablo.ust_satirlar if (kod := baslik_beyani(satir))}


def _hareket_mi(tablo: Any, k: int) -> bool:
    """A movement row: it has a date AND an amount in an amount column, and is not a tagged total line. A dated line with no amount
    ("31.01.2026;Bilgi: tüm tutarlar USD cinsindendir;;") is a note, not a movement: the guard reads it."""
    from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header

    row = tablo.satirlar[k]
    if k in tablo.toplam_satirlari or not _tarihli(row):
        return False
    return any(not bos(c) for n, c in enumerate(row) if n < len(tablo.basliklar) and norm_header(para_jetonsuz(tablo.basliklar[n])) in AMOUNT_VALUE_COLUMNS)


def _sayfa_anmalari(tablo: Any) -> set[str]:
    """ASSUMPTION GUARD input: every currency code / symbol / name mentioned outside the movement rows' own cells (`para_beyani`)."""
    hareketsiz = [row for k, row in enumerate(tablo.satirlar) if not _hareket_mi(tablo, k)]
    return disaridaki_anmalar(tablo.basliklar, tablo.ust_satirlar, hareketsiz)


# Columns that CARRY another currency by design (a rate, a counter-value): their name's code is no statement about the sheet.
_TUTARLI_PARA = re.compile(r"(?<![A-Za-z])[A-Za-z]{3}\s*[-+]?\d[\d.,]*|(?<![\d.,])[-+]?\d[\d.,]*\s*[A-Za-z]{3}(?![A-Za-z])|[$€£]\s*\d[\d.,]*|(?<![\d.,])\d[\d.,]*\s*[$€£]")
_TARIH_SUTUN_ADLARI = frozenset({"tarih", "date", "islem tarihi", "transaction date", "valor"})   # parsers.direction._DATE
_KUR_SUTUNLARI = ("kur", "karsilik", "esdeger", "rate", "equivalent", "counter")


def celiski_anmalari(tablo: Any) -> set[str]:
    """What the sheet MENTIONS outside its real movement rows, against which a sheet-level currency source is checked: the lines above
    the header, every line of the table that is not a movement (between the header and the rows, between or after them, a dated note
    without an amount, a footer, a total, a repeated header row; only a TRUE continuation line between two movements is left out, see
    `devam_mi`), and the codes in the names of columns that are NOT an amount column (an amount column's
    own name is the source) and NOT a rate / counter-value column. A movement row's own cells (its description) are not read."""
    from app.core.turkish import fold
    from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header

    def sade(h: str) -> list[str]:
        return fold(para_jetonsuz(h)).split()

    adlar = [h for h in tablo.basliklar if h and norm_header(para_jetonsuz(h)) not in AMOUNT_VALUE_COLUMNS
             and not (sade(h) and sade(h)[0] in _KUR_SUTUNLARI)]
    hareket = [k for k in range(len(tablo.satirlar)) if _hareket_mi(tablo, k)]
    ilk, son = (hareket[0], hareket[-1]) if hareket else (0, -1)
    tarih_sutunu = next((n for n, h in enumerate(tablo.basliklar) if h and norm_header(para_jetonsuz(h)) in _TARIH_SUTUN_ADLARI), None)

    def devam_mi(k: int) -> bool:
        """A TRUE continuation line: between two movements, the recognised DATE cell empty, no amount in an amount column, and some digit in
        it (a foreign amount / rate: "USD 1.000,00 KUR 35,12"). A statement without a number ("Bu hesap USD hesabıdır"), a dated note, a
        repeated header row or any line with text in its date cell is a mention."""
        row = tablo.satirlar[k]
        if tarih_sutunu is None or not ilk < k < son or tarih_sutunu >= len(row) or not bos(row[tarih_sutunu]):
            return False
        tutarli = any(not bos(c) for n, c in enumerate(row) if n < len(tablo.basliklar) and norm_header(para_jetonsuz(tablo.basliklar[n])) in AMOUNT_VALUE_COLUMNS)
        return not tutarli and any(ch.isdigit() for c in row if not bos(c) for ch in str(c))

    def devam_arti(row: list[Any]) -> list[Any]:
        """A continuation line keeps only what is NOT "<code> <amount>" / "<amount> <code>": `;USD 1.000,00 KUR 35,12;;` is a description
        (nothing left to mention), `;Bu hesap USD hesabıdır 2026;;` still mentions USD."""
        return [_TUTARLI_PARA.sub(" ", c) if isinstance(c, str) else c for c in row]

    hareketsiz = [devam_arti(row) if devam_mi(k) else row for k, row in enumerate(tablo.satirlar) if not _hareket_mi(tablo, k)]
    return disaridaki_anmalar(adlar, tablo.ust_satirlar, hareketsiz)


def _kolon_adi_para(tablo: Any) -> set[str]:
    """Currencies written in the NAME of an amount or balance column ("Giden (USD)", "Bakiye EUR", "Borç USD")."""
    from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header

    out: set[str] = set()
    for h in tablo.basliklar:
        if h and norm_header(para_jetonsuz(h)) in AMOUNT_VALUE_COLUMNS:
            out |= metindeki_para(h)
    return out


def _adsiz_kod_sutunu(tablo: Any) -> set[str]:
    """The one code of a column whose name is NOT a currency-column name but whose value is a currency code on EVERY movement
    row (and on at least two rows): only a mention. Empty when there is none, when the sheet's cells name another currency too
    (a "TL" in the descriptions) or when the column holds more than one code."""
    from app.services.ingest.recognize import _ESLER, _PARA_SUTUNLARI, anahtar
    from app.services.ingest.schemas import BANKA_EKSTRESI

    hareketler = [k for k, row in enumerate(tablo.satirlar) if _tarihli(row) and k not in tablo.toplam_satirlari]
    bilinen = set(_ESLER[BANKA_EKSTRESI]) | _PARA_SUTUNLARI
    for n, h in enumerate(tablo.basliklar):
        if not h or anahtar(h) in bilinen or len(hareketler) < 2:
            continue
        degerler = [tablo.satirlar[k][n] if n < len(tablo.satirlar[k]) else None for k in hareketler]
        if not all(para_degeri_mi(v) for v in degerler):
            continue
        kodlar = {k for v in degerler for k in metindeki_para(str(v))}
        baska = {k for i in hareketler for n2, c in enumerate(tablo.satirlar[i]) if n2 != n and isinstance(c, str) for k in metindeki_para(c)}
        return kodlar if len(kodlar) == 1 and not (baska - kodlar) else set()
    return set()


def sayfa_para_beyani(tablo: Any) -> str | None:
    """What the sheet EXPLICITLY states outside its rows' cells: strict header statements and amount column names; None when it
    states nothing, CELISKILI when those say different currencies. Nothing below the table states anything."""
    beyan = _baslik_beyanlari(tablo) | _kolon_adi_para(tablo)
    return None if not beyan else next(iter(beyan)) if len(beyan) == 1 else CELISKILI


def _sayfa_para_birimi(tablo: Any, txs: list[dict[str, Any]]) -> None:
    """Only an EXPLICIT statement of THIS sheet sets a row's currency, nearest first: the currency token in its amount cell, its
    own cell of a NAMED currency column (every named column is read), the code in the name of its amount column ("Giden (USD)"),
    a STRICT labelled statement in the sheet's header (`para_beyani.baslik_beyani`: label + one code, no second code and no number on
    the line).

    Anything else is a mere mention and never sets a currency (free text, a rate note, a description, a line below the table, ...).
    A row with no explicit source is marked `currency_sheet_only` and `hold.resolve_currency` gives it the organisation's confirmed
    base currency (marked assumed) or holds it. ASSUMPTION GUARD: it is held instead (`currency_unreadable`) when any currency code or
    symbol other than that base appears anywhere in the sheet outside the movement rows' own cells (`_sayfa_anmalari`), or when the
    sheet's amount cells / an unnamed column of one foreign code on every row name another currency. The guard never sets a currency
    and never overrides an explicit source; explicit sources that disagree hold the row. Another sheet (a summary, a hidden one)
    and the workbook's text are not sources.
    """
    beyan, adi, anma = _baslik_beyanlari(tablo), _kolon_adi_para(tablo), _sayfa_anmalari(tablo)
    # Loose mentions anywhere in the sheet outside its real movement rows (`celiski_anmalari`: title lines, notes, footers, lines
    # between the header and the rows, names of non-amount columns): never a source, but evidence a sheet-level source can contradict.
    celiski_anma = celiski_anmalari(tablo)
    # Currencies written in this sheet's amount cells or mentioned where a guess either way would be wrong.
    jetonlar = {str(tx["currency"]) for tx in txs
                if tx.get("currency_from_cell") and tx.get("currency") and not tx.get("currency_unreadable")}
    jetonlar |= _adsiz_kod_sutunu(tablo)
    for tx in txs:
        if tx.get("currency_unreadable"):
            continue
        kendi = str(tx.get("currency") or "").strip()
        kaynaklar = {c for c in (kendi, *beyan, *adi) if c}
        if len(kaynaklar) > 1:
            soz = " / ".join(sorted(kaynaklar))
            tx["currency"], tx["currency_unreadable"] = None, soz[:20]
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[para birimi] satır ve sayfa farklı para birimi söylüyor ({soz}): çelişiyor"
        elif not kendi and kaynaklar and (celisen := celiski_anma - kaynaklar):
            # CONTRADICTING DOCUMENT-LEVEL EVIDENCE: the header names one currency (an amount column's name, a strict
            # statement) and the sheet mentions ANOTHER outside its movement rows (`celiski_anmalari`). Booking either would be a guess: the row waits. A currency a
            # row writes in its own cells (`kendi`) is certain for that row and is not touched; a title that only repeats the
            # header's currency is no contradiction.
            soz = " / ".join(sorted(kaynaklar | celisen))
            tx["currency"], tx["currency_unreadable"] = None, soz[:20]
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[para birimi] sayfa başlığı ve sütun adı farklı para birimi söylüyor ({soz}): çelişiyor"
        elif kaynaklar:
            tx["currency"] = next(iter(kaynaklar))
        else:
            tx["currency_sheet_only"] = True
            if jetonlar | anma:
                tx["currency_cell_tokens"] = sorted(jetonlar | anma)


def _satir_anahtari(tx: dict[str, Any]) -> tuple[str, Any, Any, str]:
    """A row's identity for the repeat check: date, amount, DIRECTION and description (a transfer between two own
    accounts is +5.000 on one and -5.000 on the other: not the same row)."""
    return (str(tx.get("transaction_date") or "")[:10], tx.get("amount_cents"), tx.get("type"),
            str(tx.get("description") or "").strip().casefold())


def _birlestir(okunan: list[tuple[Any, list[dict[str, Any]], ReadLedger]], ledger: ReadLedger) -> list[dict[str, Any]]:
    """The rows of several sheets of one workbook, with nothing counted twice and nothing of another account mixed in.

    1. A sheet whose rows (date + amount + direction + description, as a multiset) are all among the rows of the other
       sheets OF THE SAME ACCOUNT (equal IBAN / account no, or none stated on both) is a repeat ("Tüm Hareketler" +
       "Ocak" + "Şubat"): left out, counted (`sheet_skipped`), said. A sheet of another account is never a repeat.
    2. Sheets that still share a row, or that name different accounts or currencies (each sheet's OWN header), are not
       merged: every row waits (`sheet_conflict`) and the note says which sheets the file holds.
    A sheet's own stated currency goes onto its rows, so a USD sheet is never read as lira.
    """
    from collections import Counter

    from app.services.ingest.recognize import para_sutunu_var
    from app.services.statement_account import header_identity

    adlar = [str(t.sayfa or f"Sayfa {n + 1}") for n, (t, _, _) in enumerate(okunan)]
    kimlikler = [header_identity(t.ust_metin) or "" for t, _, _ in okunan]
    sayilar = [Counter(_satir_anahtari(tx) for tx in txs) for _, txs, _ in okunan]
    dahil = list(range(len(okunan)))
    for n in sorted(range(len(okunan)), key=lambda k: (len(okunan[k][1]), -k)):
        digerleri: Counter[Any] = Counter()
        for m in dahil:
            if m != n and kimlikler[m] == kimlikler[n]:
                digerleri.update(sayilar[m])
        if okunan[n][1] and not (sayilar[n] - digerleri):
            dahil.remove(n)
            _tablo, txs, sub = okunan[n]
            sub.emitted -= len(txs)
            sub.sheet_skipped += len(txs)
            kalan = ", ".join(f"'{adlar[m]}'" for m in dahil)
            ledger.notes.append(f"'{adlar[n]}' sayfası, {kalan} sayfa(lar)ının satırlarını aynen tekrar ettiği için okunmadı "
                                f"({len(txs)} satır); aynı hareket iki kez sayılmaz.")
    for _, _, sub in okunan:
        ledger.add(sub)
    kalanlar = [okunan[n] for n in dahil]
    para = [sayfa_para_beyani(t) for t, _, _ in kalanlar]
    sutun = [para_sutunu_var(t) for t, _, _ in kalanlar]
    kimlik = {kimlikler[n] for n in dahil}      # "" (none stated) is an identity of its own: it is not "the same account"
    belirtilen = {c for c in para if c}
    cakisma: list[str] = []
    if len(belirtilen) > 1 or (belirtilen and any(c is None and not s for c, s in zip(para, sutun, strict=True))):
        cakisma.append("para birimi")
    if len(kimlik) > 1:
        cakisma.append("hesap")
    ortak = any(
        sayilar[a].keys() & sayilar[b].keys() for k, a in enumerate(dahil) for b in dahil[k + 1:]
    )
    if ortak:
        cakisma.append("kısmen çakışan satırlar")
    out: list[dict[str, Any]] = []
    for t, txs, _ in kalanlar:
        for tx in txs:
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[sayfa] {t.sayfa}"
            if cakisma:
                tx["sheet_conflict"] = True
        out.extend(txs)
    if cakisma:
        ayrinti = ", ".join(f"'{t.sayfa}'" + (f" ({c})" if c else "") for (t, _, _), c in zip(kalanlar, para, strict=True))
        ledger.notes.append(f"Dosya birden çok sayfa içeriyor ve sayfalar arasında {' / '.join(cakisma)} farkı var: "
                            f"{ayrinti}. Hiçbiri birleştirilmedi; satırlar kararınızı bekliyor.")
    return out
