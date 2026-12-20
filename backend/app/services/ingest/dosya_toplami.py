"""What the rows of a statement file add up to, per currency: the figures a person can set beside the bank's own page.

Only the file's rows are summed: every row the reader found, accepted or held (a held row is still a row of the file). It is
NOT a balance: no opening or closing figure is built from it and currencies are never added together. A row whose currency the
file does not state (blank, or one the company's confirmed currency was assumed for) is counted apart (`para` None), not
under any currency. A row without a readable amount or direction is counted in `toplanamayan` and left out of the sums:
it is missing, never zero.
"""
from __future__ import annotations

from typing import Any


def dosya_toplamlari(satirlar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """[{para, hareket, giris_kurus, cikis_kurus, toplanamayan}], one per currency the file states (A to Z), then one with
    `para` None for the rows with no stated currency (only when there are such rows)."""
    gruplar: dict[str | None, dict[str, Any]] = {}
    for r in satirlar:
        kod = str(r["currency"]).strip() if r.get("currency") and not r.get("currency_assumed") else None
        g = gruplar.setdefault(kod or None, {"para": kod or None, "hareket": 0, "giris_kurus": 0, "cikis_kurus": 0, "toplanamayan": 0})
        g["hareket"] += 1
        tutar, yon = r.get("amount_cents"), r.get("type")
        if not isinstance(tutar, int) or isinstance(tutar, bool) or yon not in ("income", "expense"):
            g["toplanamayan"] += 1
        elif yon == "income":
            g["giris_kurus"] += tutar
        else:
            g["cikis_kurus"] += tutar
    return [gruplar[k] for k in sorted(k for k in gruplar if k is not None)] + ([gruplar[None]] if None in gruplar else [])
