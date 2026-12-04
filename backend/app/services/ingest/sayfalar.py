"""Bir çalışma kitabının birden çok ekstre sayfası: para birimi sayfanın KENDİSİNDEN, tekrar sayfa hesap kimliği ve yönle.

`rows._tablo_ekstresi` her sayfayı ayrı okur; bu modül sayfalar arası kararı verir (hiçbir şey sessizce birleşmez).
"""
from __future__ import annotations

from typing import Any

from app.services.ingest.okuma import ReadLedger


def _sayfa_para_birimi(tablo: Any, txs: list[dict[str, Any]]) -> None:
    """A sheet's currency comes from THAT sheet only: its own rows' currency column, else its own header rows.

    The workbook's text is never a source (a summary sheet, a hidden sheet or another account's sheet must not speak
    for this one): a row whose sheet states none is marked `currency_sheet_only`, and `hold.resolve_currency` then
    takes the organisation's confirmed base currency (marked assumed) or holds it. A row whose own currency differs
    from its sheet's header is held, not decided.
    """
    from app.services.ingest.cells import _detect_currency

    baslik = _detect_currency(tablo.ust_metin)
    # Currencies written in this sheet's amount cells: an unlabeled row of a sheet without a header currency cannot be
    # given the base currency when they differ (`hold.resolve_currency` holds it).
    jetonlar = sorted({str(tx["currency"]) for tx in txs
                       if tx.get("currency_from_cell") and tx.get("currency") and not tx.get("currency_unreadable")})
    for tx in txs:
        if tx.get("currency_unreadable"):
            continue
        kendi = str(tx.get("currency") or "").strip()
        if baslik and kendi and kendi != baslik:
            tx["currency"], tx["currency_unreadable"] = None, f"{kendi} / sayfa başlığı {baslik}"[:20]
            tx["raw_text"] = f"{tx.get('raw_text', '')}{chr(10)}[para birimi] satır {kendi}, sayfa başlığı {baslik}: çelişiyor"
        elif baslik and not kendi:
            tx["currency"] = baslik
        elif not kendi:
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

    from app.services.ingest.cells import _detect_currency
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
    para = [_detect_currency(t.ust_metin) for t, _, _ in kalanlar]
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
