"""What the rows of a statement file add up to, per currency: the figures a person can set beside the bank's own page.

Only the file's rows are summed: every row the reader found, accepted or held (a held row is still a row of the file). It is
NOT a balance: no opening or closing figure is built from it and currencies are never added together. A row whose currency the
file does not state (blank, or one the company's confirmed currency was assumed for) is counted apart (`para` None), not
under any currency. A row without a readable amount or direction is counted in `toplanamayan` and left out of the sums:
it is missing, never zero.
"""
from __future__ import annotations

from typing import Any

from app.core.currency_totals import totals_by_currency


def _toplanir(r: dict[str, Any]) -> bool:
    tutar = r.get("amount_cents")
    return isinstance(tutar, int) and not isinstance(tutar, bool) and r.get("type") in ("income", "expense")


def dosya_toplamlari(satirlar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """[{para, hareket, giris_kurus, cikis_kurus, toplanamayan}], one per currency the file states (A to Z), then one with
    `para` None for the rows with no stated currency (only when there are such rows). The rows are split by currency with
    `app.core.currency_totals`; a currency the company's confirmed one was only assumed for counts as not stated."""
    rows = [{**r, "currency": "" if r.get("currency_assumed") else r.get("currency")} for r in satirlar]
    sayi = totals_by_currency(rows, lambda _r: 1)
    giris = totals_by_currency(rows, lambda r: r["amount_cents"] if _toplanir(r) and r["type"] == "income" else 0)
    cikis = totals_by_currency(rows, lambda r: r["amount_cents"] if _toplanir(r) and r["type"] == "expense" else 0)
    toplanamayan = totals_by_currency(rows, lambda r: 0 if _toplanir(r) else 1)
    kodlar = sorted(k for k in sayi if k) + ([""] if "" in sayi else [])
    return [{"para": k or None, "hareket": sayi[k], "giris_kurus": giris[k], "cikis_kurus": cikis[k], "toplanamayan": toplanamayan[k]}
            for k in kodlar]
