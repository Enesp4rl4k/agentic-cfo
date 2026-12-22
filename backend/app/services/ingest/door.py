"""The one door a text statement walks through, whoever the caller is.

RULE B. Every caller that turns a text file or feed into rows (the upload pipeline, the Logo and Mikro ERP
connectors, anything added later) calls `read_text_statement` and nothing else: the parser's own `parse` is never
called outside this module (tests/test_text_lines_invariant.py checks that). That gives every caller the same
things, so none of them can drop a row quietly:

  - every physical line is accounted for (`app.parsers.lines`): a line that may carry money and that no pattern
    took is HELD with its raw text, a row with a number the pattern did not account for is held ("tutar belirsiz");
  - the counts (`ReadLedger`) and the reconcile invariant (`okuma.reconcile`), so a caller can say "N satır
    hesaba katılamadı" instead of "success";
  - rows in the pipeline's own shape, with an unknown direction as None (held), never a default.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.parsers.base import BankParser, ParsedStatement
from app.parsers.lines import account_for_lines
from app.services.ingest.devir_metin import acilis_ayir
from app.services.ingest.metin_blok_kimligi import blok_acilislari, bloklara_ayir
from app.services.ingest.metin_cok_hesap import bekle, kanit
from app.services.ingest.metin_gruplari import metin_bloklari, metin_bolumleri
from app.services.ingest.okuma import ReadLedger, reconcile
from app.services.ingest.rows import _pdf_yonu, _statement_to_transactions


@dataclass
class DoorRead:
    statement: ParsedStatement
    rows: list[dict[str, Any]]            # the pipeline's rows, aligned 1:1 with `statement.transactions`
    ledger: ReadLedger
    balance_check: str

    @property
    def unaccounted(self) -> int:
        """Rows the readers lost (0 when the invariant holds); the hold step is the caller's."""
        _, lost = reconcile(self.ledger.as_dict(), len(self.rows), 0)
        return lost

    @property
    def flagged(self) -> int:
        """Rows that will wait for a person for what the reader itself found wrong with them."""
        keys = ("line_unreadable", "amount_uncertain", "zero_amount")
        return sum(1 for r in self.rows if any(r.get(k) for k in keys) or not r.get("type") or r.get("transaction_date") is None)


def read_text_statement(
    parser: BankParser, text: str, file_path: str = "", *, bank_name: str | None = None, ambiguous: bool = False,
) -> DoorRead:
    """Parse `text` with `parser` and account for every line of it."""
    statement = parser.parse(text, file_path)
    account = account_for_lines(text, statement.transactions)
    statement.transactions = account.transactions
    ledger = ReadLedger()
    ledger.absorb(account)
    rows = _statement_to_transactions(statement)
    ledger.emitted = len(rows)
    bloklar, basliklar = metin_bloklari(text, account)     # the block title each row stands under (several accounts in one text)
    bolundu = bool(basliklar) and metin_bolumleri(
        [r for i, r in enumerate(rows) if i not in basliklar], [b for i, b in enumerate(bloklar) if i not in basliklar],
    ) is not None
    # Evidence that the text holds several accounts, found before the title lines leave the rows (metin_cok_hesap.py).
    cok_hesap = kanit(text, rows, account.line_numbers, bolundu)
    blok_kimligi = bloklara_ayir(text, rows, account.line_numbers, bloklar, basliklar, bolundu) if cok_hesap else None
    if bolundu or (blok_kimligi and basliklar):
        # The text names two or more accounts (or a title that names a currency cuts it, `blok_kimligi`): a title line is what a table's one-cell title row is, not a row to hold. It leaves the
        # rows, is listed with the skipped lines, and its rows get their own chain. (A text with one title is read as before.)
        for i in sorted(basliklar):
            ledger.skip_summary(str(rows[i].get("description") or ""), "", "hesap başlığı: sonraki satırların hangi hesaba ait olduğunu söyler")
        keep = [i for i in range(len(rows)) if i not in basliklar]
        rows, statement.transactions, bloklar = [rows[i] for i in keep], [statement.transactions[i] for i in keep], [bloklar[i] for i in keep]
        blok_kimligi = [blok_kimligi[i] for i in keep] if blok_kimligi else None
        ledger.emitted = len(rows)
    ledger.balance_check = _pdf_yonu(rows, bank_name or parser.bank_display_name, text, ambiguous, ledger, bloklar)
    if cok_hesap:
        for i in blok_acilislari(rows, blok_kimligi) if blok_kimligi else ():     # another account's opening line is not a movement
            rows[i].update({"opening_balance": True, "opening_amount_cents": rows[i].get("amount_cents"), "amount_cents": None})
        bekle(rows, cok_hesap, ledger.notes, blok_kimligi)     # rows that state no currency of their own wait: never assumed to be the company's
    rows, statement.transactions = acilis_ayir(rows, statement.transactions, ledger)   # a carry-over line is not a movement
    return DoorRead(statement, rows, ledger, ledger.balance_check or "unverified")


def read_document(parser: BankParser, text: str, file_path: str = "", *, ambiguous: bool = False) -> DoorRead:
    """A single document (an invoice) is not a statement of lines: parsed and converted, no line accounting."""
    statement = parser.parse(text, file_path)
    rows = _statement_to_transactions(statement)
    status = _pdf_yonu(rows, parser.bank_display_name, text, ambiguous)
    return DoorRead(statement, rows, ReadLedger(), status)


def connector_rows(door: DoorRead, source: str) -> list[dict[str, Any]]:
    """The door's rows in the shape a connector hands to `ekle.islemleri_ekle`.

    Nothing is dropped and nothing is defaulted: an unknown direction is None, an unreadable date is None, an
    amount the reader could not stand behind is None and the raw line stands in for the description, so the row
    reaches /bekleyen-kayitlar with what the file said.
    """
    out: list[dict[str, Any]] = []
    for tx, row in zip(door.statement.transactions, door.rows, strict=True):
        unsure = bool(row.get("line_unreadable") or row.get("amount_uncertain"))
        out.append({
            "date": row.get("transaction_date"),
            "amount_cents": None if unsure or row.get("zero_amount") else row["amount_cents"],
            "type": row.get("type"),
            "description": (tx.raw_row if unsure else row["description"]) or "",
            "category": row.get("category"),
            "account_code": row.get("account_code"),
            "source": source,
            "reference": tx.reference or "",
        })
    return out


def sync_outcome(door: DoorRead) -> dict[str, Any]:
    """What a connector reports for a text pull: the counts, and whether it may say "success"."""
    counts, lost = reconcile(door.ledger.as_dict(), len(door.rows), 0)
    return {
        # "awaiting_review" is the status the rest of the app uses for "a person must look" (JobStatus): a sync
        # whose rows are lost, or whose rows wait for a person, is never "success".
        "ok": lost == 0, "status": "awaiting_review" if lost or door.flagged else "success", "unaccounted": lost,
        "held_candidates": door.flagged, "counts": counts,
        "skipped": door.ledger.summary_skipped + door.ledger.account_skipped,
    }
