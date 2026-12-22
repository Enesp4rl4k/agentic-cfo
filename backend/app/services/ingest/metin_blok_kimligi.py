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

from app.parsers.lines import read_lines
from app.services.ingest.hesap_gruplari import Key
from app.services.ingest.metin_cok_hesap import devir_noktalari, para_basliklari


def _etiketle(basliklar_siralamasi: list[int], adlar: dict[int, str | None]) -> list[dict[str, Any]]:
    return [{"no": no, "ad": adlar.get(no)} for no in basliklar_siralamasi]


def bloklara_ayir(
    text: str, rows: list[dict[str, Any]], satir_no: list[int | None], bloklar: list[Key | None], basliklar: set[int],
    bolundu: bool,
) -> list[dict[str, Any]] | None:
    """[{"no", "ad"}] per row (aligned with `rows`, title rows included) or None when the file is one whole.
    `bloklar`/`basliklar`: the title key each row stands under and which rows ARE title lines (`metin_gruplari.metin_bloklari`)."""
    if bolundu:
        return _basliklara_gore(rows, bloklar, basliklar)
    kesim: dict[int, str | None] = dict.fromkeys(devir_noktalari(rows))
    satirlar = read_lines(text)
    for n in para_basliklari(text, satir_no):
        ilk = next((i for i, m in enumerate(satir_no) if m is not None and m > n), None)
        if ilk is not None:
            kesim.setdefault(ilk, " ".join(satirlar[n].split())[:60])
    kesim.pop(0, None)
    if not kesim:
        return None
    no, ad = 1, None
    out: list[dict[str, Any]] = []
    for i in range(len(rows)):
        if i in kesim:
            no, ad = no + 1, kesim[i]
        out.append({"no": no, "ad": ad})
    return out


def _basliklara_gore(rows: list[dict[str, Any]], bloklar: list[Key | None], basliklar: set[int]) -> list[dict[str, Any]] | None:
    numaralar: dict[Key, int] = {}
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
        out.append({"no": numaralar.setdefault(anahtar, len(numaralar) + 1), "ad": ad})
    return out if len(numaralar) >= 2 else None
