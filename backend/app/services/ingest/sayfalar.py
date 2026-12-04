"""Bir çalışma kitabının birden çok ekstre sayfası: para birimi sayfanın KENDİSİNDEN, tekrar sayfa hesap kimliği ve yönle.

`rows._tablo_ekstresi` her sayfayı ayrı okur; bu modül sayfalar arası kararı verir (hiçbir şey sessizce birleşmez).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.services.ingest.dosya_sinyalleri import metindeki_para, para_jetonsuz
from app.services.ingest.okuma import ReadLedger
from app.services.ingest.table import bos

CELISKILI = "çelişkili"


_TARIH_GIBI = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")


def _alt_metin(tablo: Any) -> str:
    """The lines of the sheet's own table area that are not movements (no date cell): a total line, "Para Birimi: USD",
    "Tüm tutarlar USD cinsindendir". A movement's description is never read as a statement of the currency."""
    parcalar: list[str] = []
    for row in tablo.satirlar:
        hucreler = [c for c in row if not bos(c)]
        if any(isinstance(c, (date, datetime)) or (isinstance(c, str) and _TARIH_GIBI.fullmatch(c.strip().split(" ")[0])) for c in hucreler):
            continue
        parcalar.extend(str(c) for c in hucreler)
    return " ".join(parcalar)


def _kolon_adi_para(tablo: Any) -> set[str]:
    """Currencies written in the NAME of an amount or balance column ("Giden (USD)", "Bakiye EUR", "Borç USD")."""
    from app.parsers.direction import AMOUNT_VALUE_COLUMNS, norm_header

    out: set[str] = set()
    for h in tablo.basliklar:
        if h and norm_header(para_jetonsuz(h)) in AMOUNT_VALUE_COLUMNS:
            out |= metindeki_para(h)
    return out


def sayfa_para_beyani(tablo: Any) -> str | None:
    """What the sheet ITSELF states outside its rows' cells: its header lines, the lines below its table and its amount
    column names; None when it states nothing, CELISKILI when those say different currencies."""
    from app.services.ingest.cells import _detect_currency

    beyan = {c for c in (_detect_currency(tablo.ust_metin), _detect_currency(_alt_metin(tablo)), *_kolon_adi_para(tablo)) if c}
    return None if not beyan else next(iter(beyan)) if len(beyan) == 1 else CELISKILI


def _sayfa_para_birimi(tablo: Any, txs: list[dict[str, Any]]) -> None:
    """A row's currency comes from the SHEET'S OWN content and nothing else, closest source first: the currency in its amount
    cell, its own currency column (any recognised name, or any column of nothing but currency codes), the name of its
    amount column ("Giden (USD)"), the sheet's header lines, the lines below its table.

    Another sheet (a summary, a hidden one) and the workbook's text are never a source. If the sources a row has
    disagree, the row is held (`currency_unreadable`). A sheet that states nothing at all is marked `currency_sheet_only`,
    and `hold.resolve_currency` then takes the organisation's confirmed base currency (marked assumed) or holds it. If some
    rows write a currency in their amount cell and a row writes none, `hold.resolve_currency` holds that row too.
    """
    from app.services.ingest.cells import _detect_currency

    ust, alt, adi = _detect_currency(tablo.ust_metin), _detect_currency(_alt_metin(tablo)), _kolon_adi_para(tablo)
    # Currencies written in this sheet's amount cells: an unlabeled row of a sheet that states none cannot be given the base
    # currency when they differ (`hold.resolve_currency` holds it).
    jetonlar = sorted({str(tx["currency"]) for tx in txs
                       if tx.get("currency_from_cell") and tx.get("currency") and not tx.get("currency_unreadable")})
    for tx in txs:
        if tx.get("currency_unreadable"):
            continue
        kendi = str(tx.get("currency") or "").strip()
        kaynaklar = {c for c in (kendi, ust, alt, *adi) if c}
        if len(kaynaklar) > 1:
            soz = " / ".join(sorted(kaynaklar))
            tx["currency"], tx["currency_unreadable"] = None, soz[:20]
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[para birimi] satır ve sayfa farklı para birimi söylüyor ({soz}): çelişiyor"
        elif kaynaklar:
            tx["currency"] = next(iter(kaynaklar))
        else:
            tx["currency_sheet_only"] = True
            if jetonlar:
                tx["currency_cell_tokens"] = jetonlar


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
