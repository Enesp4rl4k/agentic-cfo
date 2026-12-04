"""Bir çalışma kitabının birden çok ekstre sayfası: para birimi sayfanın KENDİSİNDEN, tekrar sayfa hesap kimliği ve yönle.

`rows._tablo_ekstresi` her sayfayı ayrı okur; bu modül sayfalar arası kararı verir (hiçbir şey sessizce birleşmez).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.services.ingest.dosya_sinyalleri import metindeki_para, para_degeri_mi, para_jetonsuz
from app.services.ingest.okuma import ReadLedger
from app.services.ingest.para_beyani import alt_satir_anmasi, baslik_beyani
from app.services.ingest.table import bos

CELISKILI = "çelişkili"


_TARIH_GIBI = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")


def _tarihli(row: list[Any]) -> bool:
    return any(isinstance(c, (date, datetime)) or (isinstance(c, str) and _TARIH_GIBI.fullmatch(c.strip().split(" ")[0]))
               for c in row if not bos(c))


def _son_hareket(tablo: Any) -> int:
    """Index of the last row of the table that carries a date (a movement); -1 when none does."""
    return max((k for k, row in enumerate(tablo.satirlar) if _tarihli(row)), default=-1)


def _baslik_beyanlari(tablo: Any) -> tuple[set[str], set[str]]:
    """(statements, mentions) of the header lines (`para_beyani.baslik_beyani`): a line states a currency only when strict."""
    cift = [baslik_beyani(satir) for satir in tablo.ust_satirlar]
    return {k for k, _ in cift if k}, {m for _, m in cift if m}


def _alt_anmalar(tablo: Any) -> set[str]:
    """Codes of lines BELOW the last movement row that are nothing but `<currency label>: <code>` (a mention, never a statement)."""
    return {kod for row in tablo.satirlar[_son_hareket(tablo) + 1:]
            if (kod := alt_satir_anmasi(" ".join(str(c) for c in row if not bos(c))))}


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


def _toplam_satiri_paralari(tablo: Any) -> set[str]:
    """Currencies written on a TOTAL line ("Toplam Giriş;3.734,50 USD") after the last movement row: a mention, not a statement."""
    son = _son_hareket(tablo)
    return {k for i in tablo.toplam_satirlari if i > son for c in tablo.satirlar[i] if isinstance(c, str) for k in metindeki_para(c)}


def sayfa_para_beyani(tablo: Any) -> str | None:
    """What the sheet EXPLICITLY states outside its rows' cells: strict header statements and amount column names; None when it
    states nothing, CELISKILI when those say different currencies. Nothing below the table states anything."""
    beyan = _baslik_beyanlari(tablo)[0] | _kolon_adi_para(tablo)
    return None if not beyan else next(iter(beyan)) if len(beyan) == 1 else CELISKILI


def _sayfa_para_birimi(tablo: Any, txs: list[dict[str, Any]]) -> None:
    """Only an EXPLICIT statement of THIS sheet sets a row's currency, nearest first: the currency token in its amount cell, its
    own cell of a NAMED currency column (every named column is read), the code in the name of its amount column ("Giden (USD)"),
    a STRICT labelled statement in the sheet's header (`para_beyani.baslik_beyani`: label + one code, no second code and no number on
    the line).

    Anything else is a mere mention and never sets a currency: free text, a rate note, a description, a total line, a column of
    codes under another name, a line between movements, and EVERY line below the last movement row. A mention may only hold: a loose
    header line with a currency label, or a below-table line that is nothing but `<label>: <code>`, makes the rows wait when its
    code is not the currency they would otherwise get (`anma`). Another sheet (a summary, a hidden one) and the workbook's text are not
    sources either. If a row's explicit sources disagree, the row is held (`currency_unreadable`). A row with no explicit source
    is marked `currency_sheet_only`, and `hold.resolve_currency` gives it the organisation's confirmed base currency (marked
    assumed) or holds it; it also holds it when the sheet's amount cells or a mention that must not be guessed around (a total
    line, an unnamed column of one foreign code on every row) name a currency other than that base.
    """
    (beyan, anma), adi = _baslik_beyanlari(tablo), _kolon_adi_para(tablo)
    anma = anma | _alt_anmalar(tablo)     # mentions: they set nothing, they only hold
    # Currencies written in this sheet's amount cells or mentioned where a guess either way would be wrong.
    jetonlar = {str(tx["currency"]) for tx in txs
                if tx.get("currency_from_cell") and tx.get("currency") and not tx.get("currency_unreadable")}
    jetonlar |= _adsiz_kod_sutunu(tablo) | _toplam_satiri_paralari(tablo)
    for tx in txs:
        if tx.get("currency_unreadable"):
            continue
        kendi = str(tx.get("currency") or "").strip()
        kaynaklar = {c for c in (kendi, *beyan, *adi) if c}
        if len(kaynaklar) > 1:
            soz = " / ".join(sorted(kaynaklar))
            tx["currency"], tx["currency_unreadable"] = None, soz[:20]
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[para birimi] satır ve sayfa farklı para birimi söylüyor ({soz}): çelişiyor"
        elif kaynaklar and not (anma - kaynaklar):
            tx["currency"] = next(iter(kaynaklar))
        elif kaynaklar:
            soz = " / ".join(sorted(kaynaklar | anma))
            tx["currency"], tx["currency_unreadable"] = None, soz[:20]
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[para birimi] satırın para birimi ile sayfada anılan para birimi farklı ({soz}): belirsiz"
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
