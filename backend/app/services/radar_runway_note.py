"""Two measures of one company's cash, said as two measures.

The runway ("Nakit pisti") is the cash divided by the average monthly net outflow of the latest months. The radar's
gap is the week the balance goes below zero when the dated payments (invoices, cheques, rent, tax) are taken one by
one. They answer different questions and can disagree; shown side by side without a word they read as a
contradiction. Every runway block the radar carries therefore says how it was measured, and when the dated payments
show a gap it points to the gap and says which comes first.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.services.runway import lasts_beyond


def method_note(months_used: int | None) -> str:
    """How the runway was measured; the number of months is said only when the runway block states it."""
    window = f"Son {months_used} ayın" if months_used else "Son ayların"
    return f"{window} ortalama net çıkışına göre; tarihli ödemeleri saymaz."


def with_notes(line: str, runway: dict[str, Any]) -> str:
    """A runway sentence followed by how it was measured and, when there is one, where the dated payments disagree."""
    return " ".join(x for x in (line, runway.get("method_note"), runway.get("gap_note")) if line and x) or line


def annotate_runway(
    runway: dict[str, Any], gap_week: int | None, gap_start: date | None, anchor: date, none_recorded: bool
) -> dict[str, Any]:
    """The runway block with `method_note` and, when the dated payments show a gap, `gap_note`."""
    if runway.get("status") not in ("computed", "not_burning"):
        return runway  # nothing was measured: there is no method to describe
    months_used = runway.get("months_used")
    out = {**runway, "method_note": method_note(months_used), "gap_note": None, "gap_before_runway": False}
    if gap_week is None or gap_start is None:
        return out
    earlier = lasts_beyond(runway, anchor, gap_start) is True
    if none_recorded:
        base = f"Yalnızca bilinen ödemeler düşüldüğünde bakiye {gap_week}. haftada eksi görünüyor"
    else:
        base = f"Tarihli ödemeler sayıldığında bakiye {gap_week}. haftada eksiye iniyor"
    tail = (
        "; bu, yukarıdaki süreden daha erken. İki sayı farklı yöntemlerle bulunur."
        if earlier
        else ". Ayrıntı Nakit açığı kutusunda."
    )
    out["gap_note"] = base + tail
    out["gap_before_runway"] = earlier
    return out
