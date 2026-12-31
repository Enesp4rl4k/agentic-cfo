"""The statement's own running-balance column, checked for the preview: opening + movements = the closing it prints.

The arithmetic is the pipeline's (`parsers/balance_chain`): the same scan that confirms directions, in the row order the
dates allow. Nothing is corrected and nothing is blocked; a file whose check cannot be made says why, never a figure built
on a guess. Rows that wait for another reason but carry an amount and a direction ARE in the sum (the bank's balance
includes them) and are named in `bekleyen_dahil`; a row that may be a total line is no movement, so while one waits there is
no verdict. Balances a statement states in its header lines are `mutabakat`'s.

Two things are never assumed. The row ORDER decides which balance is the closing one: when neither the dates nor the
balances settle it, no figure is stated. A direction read off the balance cannot be checked by that balance: such a step is
not compared, and is counted in `adim.sayilmayan`; with no other step there is no check.
"""
from __future__ import annotations

from collections.abc import Callable
from itertools import pairwise
from typing import Any

from app.core.currency_totals import normalise, totals_by_currency
from app.parsers.balance_chain import _scan, date_orders
from app.parsers.direction import BALANCE_INCONCLUSIVE
from app.services.ingest.dosya_toplami import _paralar
from app.services.ingest.hazirla import Hazir
from app.services.ingest.hold import SUMMARY_SUSPECT
from app.services.ingest.mutabakat import MAX_SATIR, YANIT_BEKLIYOR, _dec, beyanlar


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


def _gun(r: dict[str, Any]) -> str:
    """The row's day; "" when it has none or the file does not say which number is the day."""
    return "" if r.get("date_ambiguous") else str(r.get("transaction_date") or "")[:10]


def _uclar_belli(rows: list[dict[str, Any]]) -> bool:
    """Whether the dates alone say which balance is the first and which the last: each stands on a day of its own (among
    several rows of one day the file's order may run the other way)."""
    gunler = [_gun(r) for r in rows]
    bakiyeli = [g for g, r in zip(gunler, rows, strict=True) if r.get("balance_cents") is not None]
    return all(g and gunler.count(g) == 1 for g in (bakiyeli[0], bakiyeli[-1]))


def _sira(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[int], bool] | None:
    """(the rows oldest first, the ids of those whose balance does not follow, whether a row with an amount stands outside
    the balances), or None when the order is not settled: by dates that allow one order and name both ends, or else by a
    majority of the steps reconciling in one order and fewer in the other."""
    mags = [r.get("amount_cents") for r in rows]
    dirs = [r.get("type") for r in rows]
    bals = [r.get("balance_cents") for r in rows]
    izinli = date_orders([_gun(r) for r in rows])
    adaylar = []
    for yeniden_eskiye in izinli:
        sira = list(range(len(rows)))[::-1] if yeniden_eskiye else list(range(len(rows)))
        tutan, _ters, adim, tutmayan, icinde, _ayirt, tek = _scan(sira, mags, dirs, bals)
        adaylar.append((tutan, adim, sira, {*tutmayan, *tek}, icinde))
    adaylar.sort(key=lambda a: -a[0])
    tutan, adim, sira, hatali, icinde = adaylar[0]
    bakiyeden_belli = tutan * 2 > adim and (len(adaylar) == 1 or tutan > adaylar[1][0])
    if not bakiyeden_belli and not (len(izinli) == 1 and _uclar_belli(rows)):
        return None
    disarida = any(mags[i] and bals[i] is None and i not in icinde and i not in hatali for i in sira)
    return [rows[i] for i in sira], {id(rows[i]) for i in hatali}, disarida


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
    # Everything below adds these rows up, so they must be in ONE currency. Two currencies nobody could read are not known to
    # be the same one; a currency that was only assumed is not known to be the one other rows state (`_paralar`).
    if len(totals_by_currency(_paralar(rows), lambda _r: 1)) > 1:
        return _yok("birden_cok_para_birimi")
    if any(r.get("currency_unreadable") for r in rows):
        return _yok("para_birimi_okunamadi")
    bakiyeden = [bool(r.get("direction_derived") or r.get("direction_from_balance")) for r in rows]
    if any(bakiyeden) and not any(r["type"] and not b for r, b in zip(rows, bakiyeden, strict=True)):
        return _yok("yon_bakiyeden")          # the balance cannot vouch for directions read off itself
    if any(r.get("amount_cents") is None or r["type"] not in ("income", "expense") for r in rows):
        return _yok("yon_ya_da_tutar_belirsiz")
    if any(SUMMARY_SUSPECT in (r.get("hold_reasons") or []) for r in rows):
        return _yok(YANIT_BEKLIYOR)       # counted as a movement, a total line makes a chain that holds look broken
    if sum(r.get("balance_cents") is not None for r in rows) < 2:
        return _yok("bakiye_her_satirda_yok")
    rows = [{**r, "type": None} if b else r for r, b in zip(rows, bakiyeden, strict=True)]      # not independent: not compared
    bulunan = _sira(rows)
    if bulunan is None:
        return _yok("sira_belirsiz")
    sirali, hatali, disarida = bulunan
    bakiyeli = [i for i, r in enumerate(sirali) if r.get("balance_cents") is not None]
    ilk, son = bakiyeli[0], bakiyeli[-1]
    if (
        disarida
        or any(r["amount_cents"] for r in sirali[:ilk]) or any(r["amount_cents"] for r in sirali[son + 1:])
    ):
        return _yok("bakiye_her_satirda_yok")
    adimlar = [(sirali[a + 1:b + 1], int(sirali[b]["balance_cents"]) - int(sirali[a]["balance_cents"])) for a, b in pairwise(bakiyeli)]
    sayilan = [(seg, degisim) for seg, degisim in adimlar if all(r["type"] for r in seg)]
    if not sayilan:
        return _yok("yon_bakiyeden")
    fark = sum(degisim - sum(_signed(r) for r in seg) for seg, degisim in sayilan)
    sayilmayan = len(adimlar) - len(sayilan) + (sirali[ilk]["type"] is None)       # the first row's own step too
    kapanis = int(sirali[son]["balance_cents"])
    ilk_hatali = next((r for r in sirali if id(r) in hatali), None)
    bekler = {id(r) for r in bekleyen}
    tutulan = [r for o, r in zip(okunan, rows, strict=True) if id(o) in bekler]
    # An unanswered "carried-over balance or a movement?" on the first row decides what the opening and the movements are:
    # neither is stated until it is answered. The closing, and whether the balances chain, are the same either way. Nor are they
    # stated when some of the directions they would be summed from came off the balance.
    soruda = any(k.startswith("opening_or_") for k in sirali[ilk].get("hold_reasons") or [])

    acilis = hareket = beklenen = None
    if not soruda and not sayilmayan:
        ilk_bakiye, toplam = int(sirali[ilk]["balance_cents"]) - _signed(sirali[ilk]), sum(_signed(r) for r in sirali)
        acilis, hareket, beklenen = _dec(ilk_bakiye), _dec(toplam), _dec(ilk_bakiye + toplam)

    return {
        "durum": "tutmuyor" if fark or hatali else "tutuyor",
        "para": normalise(rows[0].get("currency")) or None, "acilis": acilis, "hareket_toplami": hareket,
        "beklenen_kapanis": beklenen, "kapanis": _dec(kapanis), "fark": _dec(fark),
        "adim": {"sayilan": len(sayilan), "sayilmayan": sayilmayan},
        "satir": satir_no(ilk_hatali) if ilk_hatali is not None else None,
        "bekleyen_dahil": {"adet": len(tutulan), "satirlar": sorted({n for r in tutulan if (n := satir_no(r)) is not None})[:MAX_SATIR]},
    }
