"""A text-read PDF with several accounts: each (account, currency) keeps its OWN balance chain, as in a table (`hesap_gruplari`).

A PDF read as plain text lines has no columns, but a block title between its accounts ("Dolar Hesabı", "Para Birimi: USD", an IBAN
line) says which account the rows below it belong to, exactly as it does in a spreadsheet. Here those title lines are found in the
text (the same `hesap_gruplari.metin_basligi` rule, on lines with no date and no amount) and every parsed row is placed under the
last title above its line.

Nothing is inferred. A text without such titles, with only one account in them, with a row that stands under no title (above the
first one, a row the matching could not place), or with a row whose own currency contradicts its title, is NOT split: it is read as
one chain, exactly as before. A group that cannot be settled on its own sends the whole file back to that one chain (`rows._pdf_yonu`).
"""
from __future__ import annotations

from typing import Any

from app.parsers.lines import DATE_LIKE, LineAccount, amount_tokens, read_lines
from app.services.ingest.hesap_gruplari import Key, metin_basligi


def baslik_satiri(line: str) -> bool:
    """The line is a block title: it names a currency or an IBAN and carries no date and no amount (as in a table, a one-cell text row)."""
    return metin_basligi(line) is not None and not DATE_LIKE.search(line) and not amount_tokens(line)


def metin_bloklari(text: str, account: LineAccount) -> tuple[list[Key | None], set[int]]:
    """([the (currency, IBAN) title each of `account.transactions` stands under, None where it stands under none],
    {the transactions that ARE a title line: read as an unreadable row because a money word ("dolar") made it look like money})."""
    per_line: list[Key | None] = []
    title_lines: set[int] = set()
    block: Key | None = None
    for n, line in enumerate(read_lines(text)):
        if baslik_satiri(line):
            title = metin_basligi(line)
            block = title if isinstance(title, tuple) else None     # a title naming several currencies: the rows below cannot be told apart
            title_lines.add(n)
        per_line.append(block)
    blocks = [None if n is None else per_line[n] for n in account.line_numbers]
    titles = {i for i, (n, tx) in enumerate(zip(account.line_numbers, account.transactions, strict=True)) if n in title_lines and tx.unread}
    return blocks, titles


def metin_bolumleri(rows: list[dict[str, Any]], bloklar: list[Key | None]) -> list[list[int]] | None:
    """The row positions of each (currency, account) title in file order; None when the text is one chain as far as it says (fewer
    than two titles' groups), when a row stands under no title, or when a row's own currency contradicts its title."""
    if len(bloklar) != len(rows) or not rows or any(b is None for b in bloklar):
        return None
    groups: dict[Key, list[int]] = {}
    for i, (row, block) in enumerate(zip(rows, bloklar, strict=True)):
        assert block is not None
        own = str(row.get("currency") or "").upper()
        if own and block[0] and own != block[0]:
            return None
        groups.setdefault(block, []).append(i)
    return list(groups.values()) if len(groups) >= 2 else None


def para_birimini_yaz(rows: list[dict[str, Any]], bloklar: list[Key | None]) -> None:
    """A title that names the currency IS the file's own statement of it for the rows below: a row with no currency of its own takes it."""
    for row, block in zip(rows, bloklar, strict=True):
        if block and block[0] and not row.get("currency"):
            row["currency"] = block[0]
