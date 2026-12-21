"""Tabular rows to transactions: bank statements, account-coded ledgers and uploaded CSVs.

Moved out of app/agents/data_ingestion.py unchanged (plan v11 A0.3); that module
re-exports what its callers import from it.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

from app.core import tdhp
from app.core.turkish import fold
from app.parsers.base import ParsedStatement
from app.parsers.chain_break import CHAIN_END_NOTE, mark_chain_ends
from app.parsers.direction import (
    AMOUNT_COLUMNS,
    BALANCE_ALIASES,
    CREDIT_ALIASES,
    DEBIT_ALIASES,
    RAW_PREFIX,
    FileDirection,
    RowDirection,
    header_signature,
    norm_header,
)
from app.services.ingest.acik_kalem import CARI_ANAHTARLARI, FATURA_NO_ANAHTARLARI, VADE_ANAHTARLARI
from app.services.ingest.categories import (
    INCOME_CATEGORIES,
    KNOWN_CATEGORIES,
    _guess_category,
)
from app.services.ingest.cells import (
    _is_negative,
    _parse_amount,
    _parse_date,
)
from app.services.ingest.currencies import is_currency_code
from app.services.ingest.devir import devir_siniflari, metin_satiri
from app.services.ingest.dosya_sinyalleri import (
    BELIRSIZ_PARA_SUTUNU,
    BELIRSIZ_TARIH_SUTUNU,
    BELIRSIZ_TUTAR_SUTUNU,
    HUCRE_PARA_SUTUNU,
    PARA_BIRIMI_SUTUNLARI,
    isaretli_kurus,
    satirlari_coz,
    tutar_coz,
)
from app.services.ingest.hesap_gruplari import cozumle as resolve_file
from app.services.ingest.okuma import ReadLedger
from app.services.ingest.table import is_summary_line

logger = logging.getLogger(__name__)

# The marker keys a statement row carries between the readers and its parse: none of them is stored.
IC_ISARETLER = (RAW_PREFIX, BELIRSIZ_TARIH_SUTUNU, BELIRSIZ_TUTAR_SUTUNU, BELIRSIZ_PARA_SUTUNU, HUCRE_PARA_SUTUNU)
# Only a WHOLE field (a column name of the normalised table) is an internal name: user text that merely contains one stays.
_IC_ISARET_ADI = re.compile("(?m)(?:^|(?<=[;,\t|]))(?:" + "|".join(re.escape(k) + r"\w*" for k in IC_ISARETLER) + ")(?=$|[;,\t|])")


def belge_metni(metin: str) -> str:
    """The document's text for the audit trail and the chat index: the normalised statement's internal column names are not part of it."""
    return _IC_ISARET_ADI.sub("", metin)


def _statement_to_transactions(statement: ParsedStatement) -> list[dict[str, Any]]:
    """Convert ParsedStatement (bank parser output) to the CFO pipeline's transaction format."""
    transactions = []
    for tx in statement.transactions:
        hesap = tdhp.hesap(tx.account_code)
        transactions.append({
            "amount_cents": tx.amount_cents,
            # "" = the document did not say; resolved or held by app.services.ingest.hold.
            "currency": tx.currency or None,
            # "" = the parser could not place the direction: held, never defaulted.
            "type": tx.tx_type or None,
            "category": (
                _kodlu_kategori(hesap, tx.description) if hesap is not None
                else _guess_category(tx.description, tx.tx_type) if tx.tx_type
                else None   # chosen once a person gives the direction
            ),
            "account_code": tx.account_code,
            "description": tx.description,
            "vendor": tx.vendor,
            "transaction_date": (
                tx.date.isoformat() if tx.date and not tx.date_estimated else None
            ),
            "raw_text": (
                f"{tx.raw_row}\n[yön] {tx.confidence_note}"
                if tx.confidence_note else tx.raw_row
            ),
            # Structured parsers are high-confidence about the *rows*; they are
            # not automatically right about which way the money went. A parser
            # that knows better says so, and only then does this cap apply.
            # None stays None: a row nobody scored is unknown, not 0.95.
            "confidence": None if tx.confidence is None else min(0.95, tx.confidence),
            # Not money moved: the bank's own running total, which proves the
            # balance the statement closes on (app.services.bank_balance).
            "balance_cents": tx.balance_cents,
            # A matched row whose amount could not be read is held, never booked at 0.
            **({"zero_amount": True} if not tx.amount_cents else {}),
            # A line that looked like money and that no row pattern took: held with its raw text.
            **({"line_unreadable": True} if tx.unread else {}),
            **({"amount_uncertain": True} if tx.amount_uncertain else {}),
            **({"direction_basis": tx.direction_basis} if tx.direction_basis else {}),
        })
    return transactions


def _pdf_yonu(
    transactions: list[dict[str, Any]], bank: str, raw_text: str, ambiguous: bool = False,
    ledger: ReadLedger | None = None, bloklar: list[Any] | None = None,
) -> str:
    """Text-parsed statements get the same checks as tables: the balance verifies the directions the
    parser read (and reads them when it could not), and a statement nothing can place is held whole.

    Returns whether the running balance chain verified the statement: "verified" (three or more steps, 90%
    reconcile) or "unverified". The upload summary says which; an unverified statement is never presented as
    reconciled.

    `bloklar`: the (currency, IBAN) block title each row stands under (metin_gruplari). A text that names two or more accounts
    this way keeps one balance chain per account, as a table does; any account that cannot be settled on its own sends the whole
    text back to one chain. Without titles it is one chain, exactly as before.
    """
    from app.parsers.direction import settle_rows, verdict
    from app.services.ingest.devir_metin import acilis_isaretle
    from app.services.ingest.kategori_tamamla import fill_categories
    from app.services.ingest.metin_gruplari import metin_bolumleri, para_birimini_yaz

    parts = metin_bolumleri(transactions, bloklar) if bloklar else None
    if parts is not None and bloklar is not None:
        para_birimini_yaz(transactions, bloklar)
    # A carry-over line is the same rule as in a table (acilis_satiri): the door sets it aside (its lines stay aligned with the
    # parser's until then, so it is only marked here). A first row that may be one waits for the one question.
    acilis_isaretle(transactions, ayir=ledger is not None, zincirler=parts)
    from app.services.statement_account import account_identity

    identity = account_identity(raw_text) or ""
    hold: dict[str, Any] | None
    grouped = _gruplu_yon(transactions, parts, f"{bank}||{identity}", ambiguous, identity) if parts is not None else None
    if grouped is not None:
        state, hold = grouped
    else:
        state = verdict(
            [r.get("amount_cents") for r in transactions],
            [r["type"] if r.get("type") in ("income", "expense") else None for r in transactions],
            [r.get("balance_cents") for r in transactions], min_steps=3,
        )
        hold = settle_rows(transactions, f"{bank}||{identity}", ambiguous=ambiguous, identity=bool(identity), account=identity)
    for part in parts if grouped is not None and parts is not None else [list(range(len(transactions)))]:
        mark_chain_ends([transactions[i] for i in part])
    fill_categories(transactions)      # a direction settled from the balance chain brings its category (kategori_tamamla.py)
    # A footer-like line with a date and an amount is not part of the chain: it is held, and the statement is
    # never called verified (the summary says how many rows were outside the chain).
    outside = sum(1 for tx in transactions if tx.get("outside_chain"))
    if ledger is not None:
        ledger.outside_chain += outside
    if hold is not None:
        key = hashlib.sha1(raw_text.encode("utf-8", "ignore")).hexdigest()[:16]
        for n, tx in enumerate(transactions):
            tx["direction_file"] = {
                "key": key, "signature": hold["signature"], "reason": hold["reason"], "uniform": hold.get("uniform", False),
                "header_signature": hold.get("header_signature", hold["signature"]), "account": hold.get("account", ""),
                "read": tx.pop("direction_read", None), "balance": tx.pop("direction_balance", None),
            }
            if n == 0:
                tx["direction_question"] = hold["question"]
    return "verified" if state == "confirmed" and hold is None and not outside else "unverified"


def _gruplu_yon(
    transactions: list[dict[str, Any]], parts: list[list[int]], signature: str, ambiguous: bool, identity: str,
) -> tuple[str, None] | None:
    """Each account's rows settled by their OWN balance chain: ("confirmed" only when every chain is, None) or, when any
    account would wait for a question (or the rows of no account can be read on their own), None: the caller then reads the whole text
    as one chain. The rows are touched only when every account settles."""
    from app.parsers.direction import settle_rows, verdict

    trials: list[list[dict[str, Any]]] = [[dict(transactions[i]) for i in part] for part in parts]
    states: list[str] = []
    for sub in trials:
        states.append(verdict(
            [r.get("amount_cents") for r in sub], [r["type"] if r.get("type") in ("income", "expense") else None for r in sub],
            [r.get("balance_cents") for r in sub], min_steps=3,
        ))
        if settle_rows(sub, signature, ambiguous=ambiguous, identity=bool(identity), account=identity) is not None:
            return None
    for part, sub in zip(parts, trials, strict=True):
        for i, row in zip(part, sub, strict=True):
            transactions[i].clear()
            transactions[i].update(row)
    return ("confirmed" if all(x == "confirmed" for x in states) else "unverified"), None


_HESAP_KODU_KOLONLARI = ("hesap kodu", "hesap no", "hesap", "account_code", "account code")


def _hesap_kodlu_satir(
    hesap: tdhp.Hesap, borc: str, alacak: str, raw_amt: str, raw_desc: str, raw_cat: str,
) -> tuple[str, int, str] | None:
    """(type, signed kuruş, category) of a row whose account the map knows; None to skip it.

    The account decides direction and whether the row is a P&L event. Within an
    expense account the nature (salary, rent, …) still comes from the row's own
    words, since 7/A accounts group by function — but never an income category.
    """
    borc_k = abs(_parse_amount(borc) or 0)
    alacak_k = abs(_parse_amount(alacak) or 0)
    if not (borc_k or alacak_k):  # one signed "Tutar" column instead of Borç/Alacak
        tutar = abs(_parse_amount(raw_amt) or 0)
        borc_k, alacak_k = (tutar, 0) if _is_negative(raw_amt) else (0, tutar)
    hareket = tdhp.hareket(hesap, borc_k, alacak_k)
    if hareket is None:
        return None
    tx_type, kurus = hareket
    return tx_type, kurus, _kodlu_kategori(hesap, raw_desc, raw_cat)


def _kodlu_kategori(hesap: tdhp.Hesap, description: str, raw_cat: str = "") -> str:
    """Category of a row the account map knows: the account's own, except that
    an expense account's nature comes from the row's words when they say it."""
    if hesap.rol != "gider":
        return hesap.kategori
    cat = raw_cat.strip().lower()
    if cat in KNOWN_CATEGORIES and cat not in INCOME_CATEGORIES:
        return cat
    tahmin = _guess_category(description, "expense")
    return tahmin if tahmin != "other_expense" else hesap.kategori


_TUTAR_KOLONLARI = ("amount", "tutar", "borc", "alacak", "amount_cents")


_TARIH_KOLONLARI = ("date", "tarih", "islem tarihi", "transaction_date")


def _ilk(r_lower: dict[str, str], *anahtarlar: str) -> str:
    """The first non-empty value among these folded column names."""
    return next((r_lower[k] for k in anahtarlar if r_lower.get(k)), "")


def _yukleyenin_kategorisi(raw_cat: str, raw_desc: str, tx_type: str) -> str:
    """Category of a row without an account code.

    A category column is the uploader's word, not ours. "Gıda", "payroll",
    "sales" — all reasonable to write and none of them something this pipeline
    groups by, so an unrecognised value is worse than a guessed one: it
    disappears from every report silently. Keep it only when it is a category
    we know. "tax" on a KDV payment is the uploader saying a tax was paid, not
    that it was an expense: KDV is not on a KDV payer's P&L.
    """
    cat_lower = raw_cat.strip().lower()
    category = (
        cat_lower if cat_lower in KNOWN_CATEGORIES
        else _guess_category(raw_desc or raw_cat, tx_type)
    )
    if category == "tax" and _guess_category(raw_desc, tx_type) == "tax_payment":
        return "tax_payment"
    return category


# One list of the column names that open an invoice (number, counterparty, due date): `acik_kalem` writes them, the preview
# reports them, and nothing else is ever read as one.
_FATURA_NO_KOLONLARI = FATURA_NO_ANAHTARLARI
_CARI_KOLONLARI = CARI_ANAHTARLARI
_VADE_KOLONLARI = VADE_ANAHTARLARI
OPEN_ITEMS = "open_items"   # `direction_question["document_kind"]`: the file is a list of invoices, not a bank statement


def _fatura_alanlari(tx: dict[str, Any], r_lower: dict[str, str]) -> None:
    """An invoice list's number, counterparty and due date, when the row has them.

    The number alone is an identity; the counterparty makes it an open item. A bank
    statement has neither column, so this never changes how one is read.
    """
    no = _ilk(r_lower, *_FATURA_NO_KOLONLARI)
    if not no:
        return
    from app.core.invoice_identity import canonical_invoice_id

    tx["document_id"] = canonical_invoice_id(None, no)
    cari = _ilk(r_lower, *_CARI_KOLONLARI)
    if cari:
        tx["counterparty"] = cari
        tx["vendor"] = cari
    ham_vade = _ilk(r_lower, *_VADE_KOLONLARI)
    vade = _parse_date(ham_vade)
    if vade:
        tx["due_date"] = vade.date().isoformat()
    elif ham_vade.strip():
        # A due date the file wrote and nobody could read does not vanish: the row waits with the cell as written.
        tx["due_date_unreadable"] = ham_vade.strip()[:40]
        tx["raw_text"] += f"{chr(10)}[vade] okunamadı: {ham_vade}"


_PARA_BIRIMI_TAKMA_ADLARI = {"TL": "TRY", "TRL": "TRY", "₺": "TRY", "$": "USD", "€": "EUR", "£": "GBP"}


def _para_birimi(raw: str) -> str | None:
    """An ISO-4217 code from a currency cell; None for an empty or unreadable one."""
    code = raw.strip().upper()
    code = _PARA_BIRIMI_TAKMA_ADLARI.get(code, code)
    return code if len(code) == 3 and code.isalpha() and is_currency_code(code) else None


def _kodlu_mu(r_lower: dict[str, str]) -> bool:
    """A row whose account the map knows: the account decides its direction (`_hesap_kodlu_satir`)."""
    code = tdhp.ana_hesap(_ilk(r_lower, *_HESAP_KODU_KOLONLARI))
    return bool(code) and tdhp.hesap(code) is not None


def _csv_satiri(
    r_lower: dict[str, str], atlanan: list[str] | None, yon: RowDirection | None = None,
) -> dict[str, Any] | None:
    """One statement row (headers folded) as a pipeline transaction; None for a skipped row.

    `yon` is what `app.parsers.direction` settled for a row without a known account: its
    direction (None = held), its amount (None = unreadable), and why.
    """
    raw_desc = _ilk(r_lower, "description", "aciklama", "detay")
    raw_cat = _ilk(r_lower, "category", "kategori")
    account_code = tdhp.ana_hesap(_ilk(r_lower, *_HESAP_KODU_KOLONLARI))
    hesap = tdhp.hesap(account_code) if account_code else None
    parsed_dt = _parse_date(_ilk(r_lower, "date", "tarih", "islem tarihi"))
    sutun_para = _ilk(r_lower, *PARA_BIRIMI_SUTUNLARI).strip()
    tx: dict[str, Any] = {
        # What the row's own column says, else the currency written in its amount cell ("1.234,50 USD", read once by
        # `satirlari_coz`; a contradiction between the two arrives as BELIRSIZ_PARA_SUTUNU below); None when it says
        # nothing, and the document's header or the organisation's base currency (marked as assumed) is applied by
        # the caller (app.services.ingest.hold). It used to be "TRY" whatever the file held.
        "currency": _para_birimi(sutun_para) if sutun_para else (r_lower.get(HUCRE_PARA_SUTUNU) or None),
        **({"currency_from_cell": True} if not sutun_para and r_lower.get(HUCRE_PARA_SUTUNU) else {}),
        "description": raw_desc,
        "vendor": _ilk(r_lower, "vendor", "tedarikci") or raw_desc,
        "transaction_date": parsed_dt.isoformat() if parsed_dt else None,
        "raw_text": str({k: v for k, v in r_lower.items() if not k.startswith(IC_ISARETLER)}),   # no internal marker reaches stored data
        "account_code": account_code,
        # A code this map does not know is an income-statement account nobody
        # has classified: the row is read by its words and its sign, and says so.
        "confidence": 0.6 if account_code and hesap is None else 0.95,
    }
    stated = sutun_para
    if stated and tx["currency"] is None:
        # The row STATES a currency that cannot be read ("XXX", "a garbled symbol"): it is held with what it said and the
        # organisation's base currency is never put in its place (only a currency nobody stated may follow that rule).
        tx["currency_unreadable"] = stated[:20]
    if hesap is not None:
        raw_amt = _ilk(r_lower, "amount", "tutar") or "0"
        borc, alacak = _kolon(r_lower, DEBIT_ALIASES), _kolon(r_lower, CREDIT_ALIASES)
        satir = _hesap_kodlu_satir(hesap, borc, alacak, raw_amt, raw_desc, raw_cat)
        if satir is None:
            if atlanan is not None:
                atlanan.append(f"{account_code} {raw_desc}".strip())
            return None
        tx["type"], tx["amount_cents"], tx["category"] = satir
        return tx

    if yon is None:
        raise ValueError("a row without a known account needs its settled direction")
    tx["type"] = yon.type
    tx["amount_cents"] = yon.amount_cents
    if yon.amount_cents == 0:
        tx["zero_amount"] = True           # a meaningless row is held, never booked at 0
    if r_lower.get(BELIRSIZ_TARIH_SUTUNU):
        tx["date_ambiguous"] = True        # day-first or month-first: the file does not say (dosya_sinyalleri)
        tx["raw_text"] += f"\n[tarih] belirsiz: {r_lower[BELIRSIZ_TARIH_SUTUNU]}"
    if r_lower.get(BELIRSIZ_TUTAR_SUTUNU):
        tx["amount_uncertain"] = True      # more than two kuruş digits: not rounded, held with the cell as written
        tx["raw_text"] += f"\n[tutar] belirsiz: {r_lower[BELIRSIZ_TUTAR_SUTUNU]}"
    if r_lower.get(BELIRSIZ_PARA_SUTUNU):
        # The amount cell names a currency that contradicts the row's own currency column: held, no currency is put in.
        tx["currency"], tx["currency_unreadable"] = None, str(r_lower[BELIRSIZ_PARA_SUTUNU])[:20]
        tx["raw_text"] += f"{chr(10)}[para birimi] çelişiyor: {r_lower[BELIRSIZ_PARA_SUTUNU]}"
    if yon.mismatch:
        tx["balance_mismatch"] = True      # its balance step does not reconcile: held on its own
    if yon.outside:
        tx["outside_chain"] = True         # no balance among rows that have one: held on its own
    if yon.note:
        tx["raw_text"] += f"\n[yön] {yon.note}"
        if yon.note == CHAIN_END_NOTE:
            tx["chain_end"] = True      # the end of the chain: told in plain words (hold.row_reasons)
    if yon.type is None:
        # The category depends on the direction a person is yet to give: it is chosen when they do.
        tx["category"], tx["category_hint"] = None, raw_cat
    else:
        tx["category"] = _yukleyenin_kategorisi(raw_cat, raw_desc, yon.type)
    _fatura_alanlari(tx, r_lower)
    bakiye = isaretli_kurus(_bakiye_hucresi(r_lower))   # already read by `satirlari_coz` (one amount routine)
    if bakiye is not None:
        tx["balance_cents"] = bakiye
    return tx


def _dosya_isareti(settled: FileDirection, yon: RowDirection | None, raw_text: str) -> dict[str, Any] | None:
    """What a row of a file held whole carries: which file, why, and what the columns / the balance said."""
    if settled.hold is None or yon is None:
        return None
    return {
        "key": hashlib.sha1(raw_text.encode("utf-8", "ignore")).hexdigest()[:16],
        "signature": settled.hold["signature"], "reason": settled.hold["reason"],
        "identity": settled.hold.get("identity", False), "uniform": settled.hold.get("uniform", False),
        "header_signature": settled.hold.get("header_signature"), "account": settled.hold.get("account", ""),
        "read": yon.read, "balance": yon.balance,
    }


def hareket_siniflari(rows: list[dict[str, str]]) -> tuple[list[int], set[int], set[int], dict[int, str], set[int]]:
    """(rows without an account code, those whose description is a summary phrase, those that are NOT movements,
    the carried opening balances among them with their reason, the rows that may be one: asked).

    A carried balance or a total line is not a movement: not booked, not held, but its balance anchors the check of the
    rows around it, and its date or amount is never evidence for how the file writes dates and numbers.
    A line is a summary line only if it is structurally one: its WHOLE description is a summary phrase and it has no
    date or carries no amount. "Toplam fatura ödemesi" is a payment. A phrase line that has a date AND an amount is a
    transaction; if it does not fit the balance chain it is held ("özet satırı olabilir"), never skipped. A carry-over whose
    amount is its own balance IS skipped, and a first row that may be one waits for a question (`devir.devir_siniflari`).
    """
    uncoded = [i for i, r in enumerate(rows) if not _kodlu_mu(r)]
    date_keys = ("date", "tarih", "islem tarihi")
    phrased = {i for i in uncoded if is_summary_line(_ozet_metni(rows[i]))}
    notmoves = {
        i for i in phrased
        # no amount: a summary line. An amount but NO date cell at all: a totals row. An amount and a date
        # cell that cannot be read ("31.02.2026") is money with a broken date: a transaction, held.
        if not _tutarli(rows[i]) or not any(ch.isdigit() for ch in _ilk(rows[i], *date_keys))
    }
    # The FIRST row, when it states a balance and no amount, is the statement's opening balance, not a money row.
    if uncoded and uncoded[0] == 0 and not _tutarli(rows[0]) and isaretli_kurus(_bakiye_hucresi(rows[0])) is not None:
        notmoves.add(0)
    opening, ask = devir_siniflari(rows, uncoded, notmoves)
    return uncoded, phrased, notmoves | set(opening), opening, ask


def _try_parse_csv(
    raw_text: str, atlanan: list[str] | None = None, identity: str = "",
    ledger: ReadLedger | None = None, count_read: bool = True, kaynak_sirasi: bool = False,
) -> list[dict[str, Any]] | None:
    """Attempt deterministic CSV parsing if the text is structured CSV.

    Returns None when the text is not a statement table (the next reader may try), a list otherwise: an
    empty list means a statement was read and every row was skipped (and counted in `ledger`).

    A row naming a transfer or closing account (7x1, 690/692) is not read — it
    moves what is already counted — and is reported in `atlanan` instead.
    The direction of every other row comes from `app.parsers.direction`: one
    resolver for every upload path, and a file it cannot place is held whole,
    with one question for the file (`direction_file` / `direction_question`).

    Every row handed to this function leaves it by exactly one named bucket of `ledger`
    (app.services.ingest.okuma): emitted, blank, summary_skipped or account_skipped.
    """
    import csv
    import io

    from app.services.statement_account import account_identity

    ledger = ledger if ledger is not None else ReadLedger()
    headers: list[str] = []
    try:
        # Excel sheets are read as tab-separated and Turkish exports often use
        # ";" — the header line says which one this file uses.
        header = (raw_text.lstrip("﻿").splitlines() or [""])[0]   # CR, LF and CRLF all end a line
        delimiter = max((",", ";", "\t"), key=header.count)
        reader = csv.DictReader(io.StringIO(raw_text, newline=""), delimiter=delimiter)
        if not reader.fieldnames:
            return None
        # Headers are folded (app.core.turkish): "İşlem Tarihi", "AÇIKLAMA" and
        # "Borç" match "islem tarihi", "aciklama", "borc". A running balance
        # ("bakiye") is not a transaction amount; it is kept beside the row.
        headers = [fold(f.strip()) for f in reader.fieldnames if f]
        names = {norm_header(h) for h in headers}
        if not ((set(headers) & set(_TUTAR_KOLONLARI) or names & AMOUNT_COLUMNS)
                and set(headers) & set(_TARIH_KOLONLARI)):
            return None
        rows: list[dict[str, str]] = []
        malformed: dict[int, list[str]] = {}
        yielded = 0
        for row in reader:
            yielded += 1
            if not row or not any(row.values()):
                ledger.blank += 1
                continue
            # Cells beyond the header's width mean the row's columns are misaligned (an unquoted delimiter).
            if extra := [str(x).strip() for x in (row.get(None) or []) if str(x).strip()]:
                malformed[len(rows)] = extra
            rows.append({fold(k.strip()): (v.strip() if v else "") for k, v in row.items() if k})
        if count_read:
            ledger.read += yielded
        uncoded, phrased, notmoves, opening, ask = hareket_siniflari(rows)
        notmoves |= {i for i, r in enumerate(rows) if i not in malformed and metin_satiri(r)}
        date_keys = ("date", "tarih", "islem tarihi")
        suspects = phrased - notmoves - ask
        # EVERY date and amount cell of the file is read here, once, by the file's own evidence (dosya_sinyalleri): the
        # table reader, the generic CSV path and a re-read of a normalised upload all pass through this one call. A
        # carried balance or a total line is neither evidence nor rewritten.
        satirlari_coz(rows, frozenset(notmoves))
        has_balance = bool(set(names) & {"bakiye", "balance"})
        invoice_list = bool(names & set(_FATURA_NO_KOLONLARI))
        settled = resolve_file(
            headers, [rows[i] for i in uncoded], frozenset(k for k, i in enumerate(uncoded) if i in notmoves),
            identity or account_identity(raw_text) or "",
            {fold(f.strip()): f.strip() for f in reader.fieldnames if f},
        )
        yonler = dict(zip(uncoded, settled.rows, strict=True))
        transactions: list[dict[str, Any]] = []
        asked = False
        for i, r in enumerate(rows):
            if i in notmoves:
                ledger.skip_summary(_ozet_metni(rows[i]), _ilk(rows[i], *date_keys), opening.get(i, ""))
                continue
            tx = _csv_satiri(r, atlanan, yonler.get(i))
            if tx is None:
                ledger.account_skipped += 1
                continue
            if tx.get("outside_chain"):
                ledger.outside_chain += 1
            if kaynak_sirasi:
                tx["source_index"] = i   # this row's place among the table's data rows: the preview names its line in the file
            if i in ask:
                tx["opening_question"] = True      # a carry-over or a real first movement: nothing in the file says which
            if i in suspects and (not has_balance or (yonler.get(i) and yonler[i].mismatch)):
                tx["summary_suspect"] = True
            if i in malformed:
                tx["malformed_row"] = True
                tx["raw_text"] += chr(10) + "[fazlalık hücreler] " + " | ".join(malformed[i])
            if settled.chain_source and tx.get("type"):
                tx["sign_chain"] = settled.chain_source      # consumed (and removed) by held_direction.apply_remembered
            if mark := _dosya_isareti(settled, yonler.get(i), raw_text):
                tx["direction_file"] = mark
                if not asked and settled.hold is not None:
                    # A list of invoices (it has a document number column) is asked in the words of an invoice list, not of
                    # a bank statement: the screen reads `document_kind`.
                    question = settled.hold["question"]
                    tx["direction_question"] = {**question, "document_kind": OPEN_ITEMS} if invoice_list else question
                    asked = True
            transactions.append(tx)
        ledger.emitted += len(transactions)
        return transactions
    except Exception as exc:
        # Never swallowed: the file's layout signature and the error type are logged (no cell contents), the
        # summary tells the person another reader took over, and the next reader is tried.
        import traceback

        where = traceback.extract_tb(exc.__traceback__)[-1]
        logger.error(
            "statement reader failed signature=%s error=%s at=%s:%s",
            header_signature(headers) if headers else "?", type(exc).__name__, where.name, where.lineno,
        )
        ledger.reader_failed = True
        return None


def _ozet_metni(row: dict[str, str]) -> str:
    """What names the line: its description, or when that is empty the first cell that says anything
    (exports put "TOPLAM" in the date column of a totals row)."""
    return _ilk(row, "description", "aciklama", "detay") or next((v for v in row.values() if v), "")


def _bakiye_hucresi(r_lower: dict[str, str]) -> str:
    """The balance cell, whatever unit the header carries: "Bakiye", "Bakiye (TL)", "Bakiye TRY", "Kalan Bakiye"."""
    return _kolon(r_lower, BALANCE_ALIASES)


def _kolon(r_lower: dict[str, str], aliases: frozenset[str]) -> str:
    """The first non-empty cell of a column whose header is one of these (folded) aliases."""
    return next((v for k, v in r_lower.items() if v and norm_header(k) in aliases), "")


def _tutarli(row: dict[str, str]) -> bool:
    """Whether the row carries a debit, credit or amount that is not zero."""
    for key, cell in row.items():
        if norm_header(key) in AMOUNT_COLUMNS and tutar_coz(cell).kurus:
            return True
    return False


def _tablo_ekstresi(
    file_path: str, atlanan: list[str] | None = None, ledger: ReadLedger | None = None,
) -> list[dict[str, Any]] | None:
    """The statement table(s) inside a spreadsheet (or a PDF read by position), found under any title rows, as transactions.
    Every visible sheet that holds a complete statement table is read, each judged on its own columns, balances and
    header (currency, account, period). Sheets are NEVER merged silently (`_birlestir`): a sheet that repeats the
    rows of the others is left out and said, sheets of different accounts or currencies wait, hidden sheets are not
    read and said.
    """
    from app.services.ingest.pdf_tablo import pdf_tablolari
    from app.services.ingest.recognize import standart_csv, tablolari_sec
    from app.services.ingest.sayfalar import _birlestir, _sayfa_para_birimi
    from app.services.ingest.schemas import BANKA_EKSTRESI
    from app.services.ingest.table import OkunamayanDosya

    ledger = ledger if ledger is not None else ReadLedger()
    try:
        with open(file_path, "rb") as f:
            veri = f.read()
        tablolar = pdf_tablolari(file_path, ledger) if veri[:5] == b"%PDF-" else tablolari_sec(veri, file_path, BANKA_EKSTRESI)
    except (OSError, OkunamayanDosya):
        return None
    if not tablolar:
        return None
    if not any(t.satirlar for t in tablolar):
        # A statement table was found (its header and everything above it) and holds no movement row: an EMPTY statement.
        # It is said so; the line readers must not run over the title block and make a "row" of the period line.
        for t in tablolar:
            ledger.read += t.bos + t.baslik_tekrari
            ledger.blank += t.bos
            ledger.header_repeats += t.baslik_tekrari
        return []
    from app.services.statement_account import header_identity

    if tablolar[0].gizli_sayfalar:
        ledger.notes.append("Gizli sayfalar okunmadı: " + ", ".join(f"'{ad}'" for ad in tablolar[0].gizli_sayfalar) + ".")
    okunan: list[tuple[Any, list[dict[str, Any]], ReadLedger]] = []
    for tablo in tablolar:
        sub = ReadLedger()
        # The table reader drops only blank rows and repeated headers, and says how many.
        sub.read += len(tablo.satirlar) + tablo.bos + tablo.baslik_tekrari
        sub.blank += tablo.bos
        sub.header_repeats += tablo.baslik_tekrari
        txs = _try_parse_csv(
            standart_csv(tablo, BANKA_EKSTRESI)[0], atlanan, header_identity(tablo.ust_metin), sub, count_read=False,
            kaynak_sirasi=len(tablolar) == 1,
        )
        if txs is None and len(tablolar) > 1:
            ledger.reader_failed = ledger.reader_failed or sub.reader_failed
            continue
        _sayfa_para_birimi(tablo, txs or [])
        okunan.append((tablo, txs or [], sub))
        if txs is None:
            ledger.add(sub)
            return None
    if len(okunan) == 1:
        ledger.add(okunan[0][2])
        return okunan[0][1]
    return _birlestir(okunan, ledger)
