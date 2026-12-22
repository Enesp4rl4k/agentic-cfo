"""The cash radar's weekly table as CSV: the same figures `GET /ledger/cash-radar` answers, nothing recomputed.

Same file format as the other downloads (`services/privacy/csv_export`): UTF-8 with a byte-order mark, `,` as the
separator, plain decimal amounts, ISO dates. What the screen shows as a dash (no inflow, no cheque, no estimate) is
an EMPTY cell, never 0; amounts keep their sign. The table is in the radar's one currency; every other currency is
on its own line with its own code and no line adds two currencies together. A balance too old to net against is
written as the cumulative movement, as on the screen.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.privacy.csv_export import BOM, _encode, _text, amount
from app.services.radar_verdict import STALE

SOURCE_NOTE = "Önümüzdeki 13 hafta: açık faturalar, son bilinen banka bakiyesine karşı."
STALE_NOTE = "Bakiye eski olduğu için haftalık sütun bakiye değil, bugünden birikmiş harekettir."
HISTORY_NOTE = (
    "Girilmiş ödeme ya da alacak yok; haftalar yalnız ekstre geçmişinden çıkarılan tahminlerdir, güvence değildir."
)
PARTIAL_NOTE = "Girilmeyen ödemeler: {missing}. Rakamlar yalnız girilen kalemlere göredir."
UPDATING_NOTE = "Defter güncelleniyor; rakamlar henüz eksik olabilir."
# The radar names what is missing by code; these are the screen's words for them (`cashRadar.missingRent` ...).
MISSING_NAMES = {"rent": "kira", "payroll": "maaş", "tax": "vergi"}


def _flow(cents: int) -> str:
    """A side with nothing in it is a dash on the screen: an empty cell, not 0."""
    return amount(cents) if cents else ""


def _split(split: dict[str, int]) -> list[str]:
    """Documented / estimated / assumed, said (as on the screen) only when some of the side is not documented."""
    if not (split["estimated_cents"] + split["assumed_cents"]):
        return ["", "", ""]
    return [_flow(split["known_cents"]), _flow(split["estimated_cents"]), _flow(split["assumed_cents"])]


def _preamble(radar: dict[str, Any], generated_at: datetime) -> list[list[str]]:
    rows = [
        ["Nakit Radarı", _text(SOURCE_NOTE)],
        ["İndirilme zamanı", generated_at.strftime("%Y-%m-%d %H:%M %Z").strip()],
        ["Rapor tarihi", radar["anchor_date"]],
    ]
    if radar.get("unavailable"):
        return [*rows, ["Not", _text(radar["unavailable"])]]
    currency = radar["currency"]
    opening = radar.get("opening_cash")
    stale = radar["verdict"].get("state") == STALE
    cash = radar["starting_cash_cents"]
    label = "Son bilinen bakiye" if stale else "Başlangıç nakdi"
    rows.append([label, amount(cash), currency if cash is not None else ""])
    if cash is None:
        rows.append(["Not", "Banka bakiyesi bilinmiyor; son sütun yalnız hareketleri gösterir."])
    else:
        rows.append(["Ekstre tarihi", _text(opening["as_of"] if opening else radar["starting_cash_as_of"])])
    if opening and opening.get("basis") == "assumed" and opening.get("basis_note"):
        rows.append(["Not", _text(f"Başlangıç nakdi varsayımdır: {opening['basis_note']}")])
    if opening and opening.get("identity_note"):
        rows.append(["Not", _text(opening["identity_note"])])
    if stale:
        rows += [["Not", _text(radar["verdict"].get("text"))], ["Not", STALE_NOTE]]
    evidence = radar["verdict"].get("evidence")
    if evidence == "history":
        rows.append(["Not", HISTORY_NOTE])
    elif evidence == "partial":
        rows.append(["Not", _text(PARTIAL_NOTE.format(missing=", ".join(MISSING_NAMES.get(c, c) for c in radar["missing_essentials"])))])
    if radar.get("ledger_update") == "guncelleniyor":
        rows.append(["Not", UPDATING_NOTE])
    return rows


def _weeks(radar: dict[str, Any]) -> list[list[str]]:
    cash = radar["starting_cash_cents"]
    stale = radar["verdict"].get("state") == STALE
    known = cash is not None and not stale
    # As the screen (`routeWeeks`): from a balance that is too old only the movement is shown.
    base = cash if stale and cash is not None else 0
    header = [
        "Hafta", "Başlangıç", "Bitiş", "Para birimi", "Giriş", "Giriş belgeli", "Giriş tahmini", "Giriş varsayım",
        "Giriş içinde çek", "Çıkış", "Çıkış belgeli", "Çıkış tahmini", "Çıkış varsayım", "Çıkış içinde çek",
        "Bakiye" if known else "Birikmiş hareket",
    ]
    return [header] + [
        [
            str(w["week"]), w["start_date"], w["end_date"], radar["currency"],
            _flow(w["inflow_cents"]), *_split(w["inflow_basis"]), _flow(w["cheque_inflow_cents"]),
            _flow(w["outflow_cents"]), *_split(w["outflow_basis"]), _flow(w["cheque_outflow_cents"]),
            amount(w["end_balance_cents"] - base),
        ]
        for w in radar["weeks"]
    ]


def _outside(radar: dict[str, Any]) -> list[list[str]]:
    """What the page lists beside the table because it is in no figure of it."""
    currency = radar["currency"]
    rows: list[list[str]] = [["Not", _text(line)] for line in radar["not_included"]]
    for label, key in (
        ("Vadesi olmayan alacak", "undated_receivables_cents"),
        ("Vadesi olmayan borç", "undated_payables_cents"),
        ("13 hafta sonrası", "beyond_horizon_cents"),
    ):
        if radar[key] > 0:
            rows.append([label, amount(radar[key]), currency])
    for item in radar["overdue_receivables"]:
        rows.append([
            "Beklenen günü geçmiş alacak (sayılmadı)", amount(item["amount_cents"]), currency,
            _text(item["counterparty"]), item["expected_date"],
        ])
    for other in radar["other_currency_balances"]:
        rows.append([
            "Başka para biriminde bakiye (eklenmedi)", amount(other["balance_cents"]), _text(other["currency"]),
            _text(other["as_of"]),
        ])
    for unproven in radar["unproven_statements"]:
        rows.append(["Doğrulanamayan ekstre", _text(unproven.get("filename")), _text(unproven.get("reason"))])
    return [["Radara dahil değil"], *rows] if rows else []


def radar_csv(radar: dict[str, Any], generated_at: datetime) -> bytes:
    """`radar` is the payload of `GET /ledger/cash-radar` (`CashRadar.to_dict()`, or `unavailable_radar`)."""
    rows = _preamble(radar, generated_at)
    if not radar.get("unavailable"):
        rows += [[], *_weeks(radar)]
        if outside := _outside(radar):
            rows += [[], *outside]
    return (BOM + _encode(rows)).encode("utf-8")
