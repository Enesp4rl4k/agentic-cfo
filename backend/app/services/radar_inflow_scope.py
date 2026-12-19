"""What the radar's inflows are, said once for every screen and mail that states a gap.

The radar carries known payments forward but no new sales: a company that has recorded no open receivables
shows no inflow in any week, and "the balance goes negative" is then a statement about the known payments
only. The sentences here are data on the radar (`CashRadar.inflow_scope`) so the radar page, `/bu-hafta`, the
Monday mail and the printed weekly summary all say the same thing, with the count and total that stand behind it.

Promised days are not used by the radar (it places a receivable by its due date and the customer's usual delay),
so the statement does not claim promises are in.
"""

from __future__ import annotations

from typing import Any

from app.core.currency_totals import fmt_money
from app.services.held_open_invoices import sentence as held_sentence_of
from app.services.radar_cheques import CHEQUE_INSTRUMENTS
from app.services.radar_items import RadarItem

STATEMENT = (
    "Girişlerde yalnızca kayıtlı açık alacaklar var (söz verilen tarihler hesaba katılmaz); yeni satışlar dahil "
    "değil. İleri haftalar gerçekte olduğundan kötü görünebilir."
)
STATEMENT_WITH_CHEQUES = (
    "Girişlerde kayıtlı açık alacaklar ve sizin girdiğiniz çekler var (söz verilen tarihler hesaba katılmaz); yeni "
    "satışlar dahil değil. İleri haftalar gerçekte olduğundan kötü görünebilir."
)
NO_RECEIVABLES = "Kayıtlı alacak yok; yalnızca bilinen ödemeler düşüldü."


def held_sentence(count: int) -> str:
    """"No receivables" is not true while invoices wait for their direction answer: say that instead."""
    return f"{held_sentence_of(count)} Yalnızca bilinen ödemeler düşüldü."


def overdue_line(rec_count: int, rec_cents: int, pay_count: int, pay_cents: int, currency: str) -> str | None:
    """The rule for items whose day has passed, said with its counts and amounts (None when there are none).

    A past-due payable is owed now, so the radar writes it into week 1; a past-due receivable has no day it will be
    collected (the documents do not say), so it is not an inflow in any week: it is listed apart and called about.
    """
    parts = []
    if rec_count:
        parts.append(
            f"Vadesi geçmiş {rec_count} alacak ({fmt_money(rec_cents, currency)}) girişlere eklenmedi: "
            "ne zaman tahsil edileceği bilinmiyor."
        )
    if pay_count:
        parts.append(f"Vadesi geçmiş {pay_count} borç ({fmt_money(pay_cents, currency)}) bu haftanın çıkışına yazıldı.")
    return " ".join(parts) or None


def inflow_scope(
    receivables: list[list[RadarItem]], currency: str, held_invoices: int = 0, overdue: str | None = None
) -> dict[str, Any]:
    """The inflows the weeks include: how many, how much (in the radar's currency, never summed with another).

    `held_invoices`: open invoices uploaded but waiting for the direction answer; "no receivables" is then not said,
    the held sentence is. `overdue`: `overdue_line`, the rule for past-due receivables and payables.
    """
    items = [r for week in receivables for r in week]
    count, total = len(items), sum(r.amount_cents for r in items)
    none = count == 0
    cheques = [r for r in items if r.instrument in CHEQUE_INSTRUMENTS]
    cheque_total = sum(r.amount_cents for r in cheques)
    statement = STATEMENT_WITH_CHEQUES if cheques else STATEMENT
    cheque_line = (
        f"Bunların {len(cheques)} kalemi ({fmt_money(cheque_total, currency)}) çektir: bankada kanıtlanmış para değil, "
        "yalnız tahsil edilirse sayılır."
        if cheques
        else None
    )
    line = (
        "Dahil edilen giriş yok (0 kalem)."
        if none
        else f"Dahil edilen girişler: {count} kalem, {fmt_money(total, currency)}."
    )
    return {
        "currency": currency,
        "included_count": count,
        "included_cents": total,
        "none_recorded": none,
        "statement": statement,
        "cheque_count": len(cheques),
        "cheque_cents": cheque_total,
        "cheque_line": cheque_line,
        "no_receivables": _no_receivables(none, held_invoices),
        "included_line": line,
        "overdue_line": overdue,
        "text": " ".join(
            x for x in ((held_sentence(held_invoices) if held_invoices else NO_RECEIVABLES) if none else None, statement, line, cheque_line, overdue) if x
        ),
    }


def _no_receivables(none: bool, held_invoices: int) -> str | None:
    if not none:
        return None
    return held_sentence(held_invoices) if held_invoices else NO_RECEIVABLES
