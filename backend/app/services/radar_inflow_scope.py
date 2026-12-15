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
from app.services.radar_items import RadarItem

STATEMENT = (
    "Girişlerde yalnızca kayıtlı açık alacaklar var (söz verilen tarihler hesaba katılmaz); yeni satışlar dahil "
    "değil. Bu yüzden ileri haftalar olduğundan kötü görünebilir."
)
NO_RECEIVABLES = "Kayıtlı alacak yok; yalnızca bilinen ödemeler düşüldü."


def inflow_scope(receivables: list[list[RadarItem]], currency: str) -> dict[str, Any]:
    """The inflows the weeks include: how many, how much (in the radar's currency, never summed with another)."""
    items = [r for week in receivables for r in week]
    count, total = len(items), sum(r.amount_cents for r in items)
    none = count == 0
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
        "statement": STATEMENT,
        "no_receivables": NO_RECEIVABLES if none else None,
        "included_line": line,
        "text": f"{NO_RECEIVABLES} {STATEMENT} {line}" if none else f"{STATEMENT} {line}",
    }
