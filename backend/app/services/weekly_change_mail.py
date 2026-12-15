"""The "Geçen haftadan bu yana" block of the Monday e-mail: plain Turkish lines, one fact each, no verdict.

Every line states both sides and the difference; a line is left out only when both sides are empty (zeros are
written when only one side is). Where the records say a difference is only news to us it says "yeni yüklenen
veriden geliyor"; where they cannot tell, "ayırt edilemiyor". Nothing says one thing happened because of another.
"""
from __future__ import annotations

from typing import Any

from app.core.currency_totals import fmt_money
from app.core.turkish import long_date

HEADING = "Geçen haftadan bu yana"
NO_PREVIOUS_LINE = f"{HEADING}: Geçen hafta için kayıtlı bir özet yok."
BALANCE_FROM_NEW_STATEMENT = "Bu fark yeni yüklenen ekstreden geliyor."
BALANCE_UNDISTINGUISHABLE = "Farkın nereden geldiği ayırt edilemiyor."


def _money(totals: list[dict[str, Any]]) -> str:
    return ", ".join(fmt_money(t["amount_cents"], t["currency"]) for t in totals) or "—"


def _signed(cents: int, currency: str) -> str:
    return ("+" if cents > 0 else "-" if cents < 0 else "") + fmt_money(abs(cents), currency)


def origin_note(origins: dict[str, int]) -> str:
    """"(2 tanesi hafta içinde oldu; 1 tanesi yeni yüklenen veriden geliyor)" or "" when no record says."""
    parts = [
        f"{origins[key]} tanesi {text}"
        for key, text in (("world", "hafta içinde oldu"), ("new_data", "yeni yüklenen veriden geliyor"),
                          ("undetermined", "ayırt edilemiyor"))
        if origins.get(key)
    ]
    return f" ({'; '.join(parts)})" if parts else ""


def _side(side: dict[str, Any] | None, currency: str, missing: str) -> str:
    if side is None:
        return missing
    return f"{fmt_money(side['balance_cents'], currency)} ({long_date(side['as_of'])} tarihli ekstre)"


def balance_line(row: dict[str, Any]) -> str:
    cur = row["currency"]
    line = f"Banka bakiyesi ({cur}): {_side(row['then'], cur, 'geçen özette yok')} → {_side(row['now'], cur, 'şimdi yok')}"
    if row["diff_cents"] is not None:
        line += f"; fark {_signed(row['diff_cents'], cur)}"
    line += "."
    if row["origin"] == "new_data":
        line += f" {BALANCE_FROM_NEW_STATEMENT}"
    elif row["origin"] == "undetermined":
        line += f" {BALANCE_UNDISTINGUISHABLE}"
    if row["stale"]:
        line += f" Bu haftanın ekstresi {row['age_days']} günlük; karşılaştırma güncel değil."
    return line


def _count_line(title: str, unit: str, row: dict[str, Any], extra: str = "") -> str:
    return f"{title}: {row['count']} {unit}, {_money(row['totals'])}{extra}{origin_note(row['origins'])}."


def _paired(title: str, rows: list[tuple[str, dict[str, Any]]]) -> str | None:
    if all(r["is_empty"] for _, r in rows):
        return None
    return f"{title}: " + "; ".join(f"{r['count']} {unit} ({_money(r['totals'])})" for unit, r in rows) + "."


def _collected(row: dict[str, Any]) -> str | None:
    if row["is_empty"]:
        return None
    promised = row.get("with_promise")
    extra = f"; {promised} tanesinde söz verilmişti" if promised else ""
    return _count_line("Tahsil edilen", "alacak", row, extra)


def _promises(row: dict[str, Any]) -> str | None:
    if row.get("restricted") or all(row[g]["is_empty"] for g in ("kept", "passed", "new")):
        return None
    return (f"Sözler: {row['kept']['count']} söz tuttu (ödeme söz tarihinde ya da önce), "
            f"{row['passed']['count']} söz tarihi geçti ve o güne kadar ödeme yok, {row['new']['count']} yeni söz kaydedildi.")


def _entered(row: dict[str, Any]) -> str | None:
    if row["is_empty"]:
        return None
    kinds = {"tax": "vergi", "cheque": "çek", "promissory_note": "senet"}
    named = [f"{label} {n}" for key, label in kinds.items() if (n := sum(1 for r in row["records"] if r["instrument"] == key))]
    extra = f" ({', '.join(named)})" if named else ""
    return _count_line("Önümüzdeki 14 güne giren yükümlülükler", "kalem", row, extra)


def _new_data(row: dict[str, Any]) -> str | None:
    if row["is_empty"]:
        return None
    return (f"Yeni veri: {row['files']['count']} dosya yüklendi, {row['rows_added']} satır eklendi, "
            f"{row['waiting']['now']} kayıt incelemenizi bekliyor.")


def change_lines(change: dict[str, Any] | None, base_url: str | None = None) -> list[str]:
    """The block as paragraphs (one paragraph, the heading first). Nothing when there is no change dict at all."""
    if not change:
        return []
    previous = change.get("previous") or {}
    if not previous.get("available") or not change.get("rows"):
        return [NO_PREVIOUS_LINE]
    rows = change["rows"]
    head = f"{HEADING} (karşılaştırılan özet: {long_date(previous['anchor_date'])}, {previous['days_apart']} gün önce):"
    lines = [balance_line(r) for r in rows["balances"]["rows"]]
    lines += [
        _collected(rows["collected"]),
        _paired("Vadesi yeni geçen", [("alacak", rows["overdue_receivables"]), ("ödeme", rows["overdue_payables"])]),
        _promises(rows["promises"]),
        None if rows["payables_paid"]["is_empty"] else _count_line("Ödenen borçlar", "kalem", rows["payables_paid"]),
        _entered(rows["entered_window"]),
        _new_data(rows["new_data"]),
    ]
    decided = rows["decisions"]
    if not decided.get("restricted") and decided["count"]:
        lines.append(f"Alınan kararlar: {decided['count']}.")
    body = [f"- {x}" for x in lines if x]
    link = [f"Ayrıntı ve kayıtlar: {base_url}/bu-hafta#degisim"] if base_url else []
    return ["\n".join([head, *body, *link])]
