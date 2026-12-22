"""Which account block each row of a multi-account text PDF stands in: the identity a held row carries so one currency can be chosen
for a whole block (`services/held_currency_blocks.py`) instead of row by row.

Nothing is inferred here either: the blocks are cut exactly where the evidence of `metin_cok_hesap` says a new account starts

  * the rows were split by their titles (`metin_gruplari`): one block per title key, the title line's text names it;
  * a carry-over line in the middle of the file that continues neither neighbour's balance: the block starts at that line;
  * a title between rows that names a currency no earlier line named: the block starts at the first row below it.

All or nothing: when no cut point is known, or a row cannot be placed, NO row gets a block and the file is offered as one whole
(with the plain statement that every row will get the same currency). A block is a number (1, 2, ...) in file order and, where the
file wrote one, the title text. It carries no currency: the person chooses it.
"""
from __future__ import annotations

from typing import Any

from app.parsers.acilis_satiri import names_carry_over
from app.parsers.lines import read_lines
from app.services.ingest.hesap_gruplari import Key, metin_basligi
from app.services.ingest.metin_cok_hesap import devir_noktalari, para_basliklari
from app.services.ingest.metin_gruplari import baslik_satiri


def _etiketle(basliklar_siralamasi: list[int], adlar: dict[int, str | None]) -> list[dict[str, Any]]:
    return [{"no": no, "ad": adlar.get(no)} for no in basliklar_siralamasi]


def bloklara_ayir(
    text: str, rows: list[dict[str, Any]], satir_no: list[int | None], bloklar: list[Key | None], basliklar: set[int],
    bolundu: bool,
) -> list[dict[str, Any]] | None:
    """[{"no", "ad"}] per row (aligned with `rows`, title rows included) or None when the file is one whole.
    `bloklar`/`basliklar`: the title key each row stands under and which rows ARE title lines (`metin_gruplari.metin_bloklari`)."""
    if bolundu:
        return _basliklara_gore(rows, bloklar, basliklar, text)
    kesim: dict[int, str | None] = dict.fromkeys(devir_noktalari(rows))
    satirlar = read_lines(text)
    for n in para_basliklari(text, satir_no):
        ilk = next((i for i, m in enumerate(satir_no) if m is not None and m > n), None)
        if ilk is not None:
            kesim.setdefault(ilk, " ".join(satirlar[n].split())[:60])
    kesim.pop(0, None)
    if not kesim:
        return None
    adlar = _baslik_adlari(text)
    no, ad = 1, None
    out: list[dict[str, Any]] = []
    for i in range(len(rows)):
        if i in kesim:
            no, ad = no + 1, kesim[i]
        anahtar = bloklar[i] if i < len(bloklar) else None
        out.append({"no": no, "ad": ad or (adlar.get(anahtar) if anahtar is not None else None)})
    return out


def _baslik_adlari(text: str) -> dict[Key, str]:
    """The text of the first title line of each (currency, IBAN) title: a title that is only a line of the text (an IBAN, no date, no amount)
    is no row, so its words would never reach the person who has to pick that block's currency."""
    out: dict[Key, str] = {}
    for line in read_lines(text):
        if baslik_satiri(line) and isinstance(anahtar := metin_basligi(line), tuple):
            out.setdefault(anahtar, " ".join(line.split())[:60])
    return out


def _basliklara_gore(
    rows: list[dict[str, Any]], bloklar: list[Key | None], basliklar: set[int], text: str,
) -> list[dict[str, Any]] | None:
    numaralar: dict[Key, int] = {}
    adlar = _baslik_adlari(text)
    ad: str | None = None
    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        if i in basliklar:
            ad = " ".join(str(row.get("description") or "").split())[:60] or None
            out.append({"no": 0, "ad": ad})      # the title line leaves the rows; it holds no number
            continue
        anahtar = bloklar[i] if i < len(bloklar) else None
        if anahtar is None:
            return None
        out.append({"no": numaralar.setdefault(anahtar, len(numaralar) + 1), "ad": adlar.get(anahtar) or ad})
    return out if len(numaralar) >= 2 else None


def blok_acilislari(rows: list[dict[str, Any]], kimlik: list[dict[str, Any]]) -> list[int]:
    """The rows that OPEN a later block as a carry-over line ("Devir Bakiye") whose amount is its own balance: another account's opening balance,
    not a movement. The same rule as the file's first carry-over line (`acilis_satiri`), which the table and the first block already
    apply: only a chain that continues it was recognised, so a new account's opening line stayed a row of the next block with no direction,
    and that block could not be answered as a whole. Anything that does not read exactly so stays a row (and a question)."""
    out: list[int] = []
    onceki: int | None = None
    for i, (row, blok) in enumerate(zip(rows, kimlik, strict=False)):
        no = blok.get("no")
        if onceki is not None and no != onceki and no:
            amount, balance = row.get("amount_cents"), row.get("balance_cents")
            if names_carry_over(str(row.get("description") or "")) and isinstance(amount, int) and amount and balance is not None and abs(balance) == amount:
                out.append(i)
        if no:
            onceki = no
    return out
