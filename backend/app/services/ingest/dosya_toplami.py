"""What the rows of a statement file add up to, per currency: the figures a person can set beside the bank's own page.

Only the file's rows are summed, and only the accepted ones: a row that waits for a person's answer is in NO total; it is
said apart (`bekleyen`, per currency). It is
NOT a balance: no opening or closing figure is built from it and currencies are never added together. A row whose currency the
file does not state (blank, or one the company's confirmed currency was assumed for) is counted apart (`para` None), not
under any currency. A row without a readable amount or direction is counted in `toplanamayan` and left out of the sums:
it is missing, never zero.
"""
from __future__ import annotations

from typing import Any

from app.core.currency_totals import totals_by_currency

_YON_NEDENLERI = frozenset({"direction_unknown", "direction_file_unknown", "balance_chain_start"})


def yon_belirsiz(r: dict[str, Any]) -> bool:
    return any(k in _YON_NEDENLERI for k in r.get("hold_reasons") or [])


def _toplanir(r: dict[str, Any]) -> bool:
    tutar = r.get("amount_cents")
    return isinstance(tutar, int) and not isinstance(tutar, bool) and r.get("type") in ("income", "expense")


def _yonu_belli(r: dict[str, Any]) -> dict[str, Any]:
    """A waiting row whose direction the reader could not tell keeps no direction: it is never guessed into a sum."""
    return {**r, "type": None} if yon_belirsiz(r) else r


def _ozet(rows: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    sayi = totals_by_currency(rows, lambda _r: 1)
    giris = totals_by_currency(rows, lambda r: r["amount_cents"] if _toplanir(r) and r["type"] == "income" else 0)
    cikis = totals_by_currency(rows, lambda r: r["amount_cents"] if _toplanir(r) and r["type"] == "expense" else 0)
    toplanamayan = totals_by_currency(rows, lambda r: 0 if _toplanir(r) else 1)
    return {k: {"hareket": sayi[k], "giris_kurus": giris[k], "cikis_kurus": cikis[k], "toplanamayan": toplanamayan[k]} for k in sayi}


def _paralar(satirlar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**r, "currency": "" if r.get("currency_assumed") else r.get("currency")} for r in satirlar]


def dosya_toplamlari(satirlar: list[dict[str, Any]], bekleyen: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """[{para, hareket, giris_kurus, cikis_kurus, toplanamayan, bekleyen?}], one per currency the file states (A to Z), then
    one with `para` None for the rows with no stated currency (only when there are such rows). `satirlar` are the rows that
    count; `bekleyen` (rows waiting for an answer) never enter those figures and are summed apart. A currency the company's
    confirmed one was only assumed for counts as not stated. A waiting row whose direction is in doubt is not summed."""
    kabul = _ozet(_paralar(satirlar))
    bekler = _ozet(_paralar([_yonu_belli(r) for r in bekleyen or []]))
    hepsi = {*kabul, *bekler}
    bos = {"hareket": 0, "giris_kurus": 0, "cikis_kurus": 0, "toplanamayan": 0}
    return [{"para": k or None, **kabul.get(k, bos), **({"bekleyen": bekler[k]} if k in bekler else {})}
            for k in sorted(k for k in hepsi if k) + ([""] if "" in hepsi else [])]
