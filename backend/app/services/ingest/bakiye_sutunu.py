"""The statement's own running-balance column, checked for the preview: opening + movements = the closing it prints.

The arithmetic is the pipeline's (`parsers/balance_chain`): the same scan that confirms directions, in the row order the
dates allow. Nothing is corrected and nothing is blocked; a file whose check cannot be made says why, never a figure built
on a guess. Rows that wait for another reason but carry an amount and a direction ARE in the sum (the bank's balance
includes them) and are named in `bekleyen_dahil`. Balances a statement states in its header lines are `mutabakat`'s.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.parsers.balance_chain import BOTH_ORDERS, Chain, _chain, date_orders
from app.parsers.direction import BALANCE_INCONCLUSIVE
from app.services.ingest.hazirla import Hazir
from app.services.ingest.mutabakat import MAX_SATIR, _dec, beyanlar


def _yok(neden: str) -> dict[str, Any]:
    return {"durum": "kontrol_edilemedi", "neden": neden}


def _yon(r: dict[str, Any]) -> str | None:
    """The row's direction as the FILE states it: the booked one; for a row held only because the balance does not fit it,
    what its column says. Nothing else (a convention nobody could prove, a sign, a direction read off the balance) is used."""
    if r.get("type") in ("income", "expense"):
        return str(r["type"])
    if r.get("balance_mismatch"):
        return r.get("column_read")
    dosya = r.get("direction_file") or {}
    return dosya.get("read") if dosya.get("reason") == BALANCE_INCONCLUSIVE else None


def _signed(r: dict[str, Any]) -> int:
    return int(r["amount_cents"]) if r["type"] == "income" else -int(r["amount_cents"])


def _sira(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], Chain] | None:
    """(the rows oldest first, the chain) in the one order that explains the balances best; None when two orders explain
    them equally well and end on different balances."""
    mags = [r.get("amount_cents") for r in rows]
    dirs = [r.get("type") for r in rows]
    bals = [r.get("balance_cents") for r in rows]
    izinli = date_orders([str(r.get("transaction_date") or "") for r in rows])
    zincirler = [_chain(mags, dirs, bals, (o,)) for o in BOTH_ORDERS if o in izinli]
    en_iyi = max(zincirler, key=lambda c: (c.matches, -len(c.bad)))
    es = [c for c in zincirler if (c.matches, len(c.bad)) == (en_iyi.matches, len(en_iyi.bad))]
    sirali = [rows[::-1] if c.newest_first else rows for c in es]
    if len({next(r["balance_cents"] for r in reversed(s) if r.get("balance_cents") is not None) for s in sirali}) > 1:
        return None
    return sirali[0], es[0]


def bakiye_sutunu(
    hazir: Hazir, kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]],
    satir_no: Callable[[dict[str, Any]], int | None],
) -> dict[str, Any] | None:
    """The check, or None when the file is not a table of rows with balances to check (MT940 and header-stated balances
    have their own, `mutabakat`)."""
    if hazir.mt940 is not None or hazir.tablo is None:
        return None
    okunan = sorted([*kabul, *bekleyen], key=lambda r: r.get("source_index") or 0)
    rows = [{**r, "type": _yon(r)} for r in okunan]
    if not any(r.get("balance_cents") is not None for r in rows):
        return None if beyanlar(hazir.tablo) else _yok("bakiye_sutunu_yok")
    if hazir.tablolar > 1:
        return _yok("birden_cok_sayfa")
    paralar = {str(r.get("currency") or "") for r in rows}
    if len(paralar) > 1:
        return _yok("birden_cok_para_birimi")
    if any(r.get("amount_cents") is None or r["type"] not in ("income", "expense") for r in rows):
        return _yok("yon_ya_da_tutar_belirsiz")
    if any(r.get("direction_from_balance") for r in rows):
        return _yok("yon_bakiyeden")          # the balance cannot vouch for directions read off itself
    bulunan = _sira(rows)
    if bulunan is None:
        return _yok("sira_belirsiz")
    sirali, zincir = bulunan
    bakiyeli = [i for i, r in enumerate(sirali) if r.get("balance_cents") is not None]
    ilk, son = bakiyeli[0], bakiyeli[-1]
    if (
        len(bakiyeli) < 2 or zincir.outside
        or any(r["amount_cents"] for r in sirali[:ilk]) or any(r["amount_cents"] for r in sirali[son + 1:])
    ):
        return _yok("bakiye_her_satirda_yok")
    acilis = int(sirali[ilk]["balance_cents"]) - _signed(sirali[ilk])
    hareket = sum(_signed(r) for r in sirali)
    kapanis = int(sirali[son]["balance_cents"])
    fark = kapanis - (acilis + hareket)
    hatali = {id(rows[i]) for i in (*zincir.bad, *zincir.isolated)}
    ilk_hatali = next((r for r in sirali if id(r) in hatali), None)
    tutulan = [r for r in rows if r.get("hold_reasons")]
    # An unanswered "carried-over balance or a movement?" on the first row decides what the opening and the movements are:
    # neither is stated until it is answered. The closing, and whether the balances chain, are the same either way.
    soruda = any(k.startswith("opening_or_") for k in sirali[ilk].get("hold_reasons") or [])

    def bilinirse(kurus: int) -> str | None:
        return None if soruda else _dec(kurus)

    return {
        "durum": "tutmuyor" if fark or hatali else "tutuyor",
        "para": next(iter(paralar)) or None, "acilis": bilinirse(acilis), "hareket_toplami": bilinirse(hareket),
        "beklenen_kapanis": bilinirse(acilis + hareket), "kapanis": _dec(kapanis), "fark": _dec(fark),
        "satir": satir_no(ilk_hatali) if ilk_hatali is not None else None,
        "bekleyen_dahil": {"adet": len(tutulan), "satirlar": sorted({n for r in tutulan if (n := satir_no(r)) is not None})[:MAX_SATIR]},
    }
