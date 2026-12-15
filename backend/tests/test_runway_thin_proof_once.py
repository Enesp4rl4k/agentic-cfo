"""A balance with several weaknesses says "Bakiye zayıf kanıta dayanıyor" once, with every weakness inside.

The builder used to emit one sentence per weakness, each with the same opening, so the runway text on the weekly
screen, the Monday bulletin and the CFO page read "Bakiye zayıf kanıta dayanıyor (a), varsayım olarak alındı. Bakiye
zayıf kanıta dayanıyor (b), varsayım olarak alındı." The repetition was made here (`runway.balance_reasons`), not
by the screens, so it is fixed here and every surface that reads the block follows.
"""
from __future__ import annotations

from typing import Any

from app.services.runway import balance_reasons, compute_runway, runway_line
from app.services.runway_display import runway_for_display

OPENING_SENTENCE = "Bakiye zayıf kanıta dayanıyor"


def _opening(note: str) -> dict[str, Any]:
    return {"balance_cents": 7_500_00, "as_of": "2026-03-31", "age_days": 3, "stale": False, "stale_after_days": 14,
            "filename": "e.csv", "basis": "assumed", "basis_note": note, "accounts": []}


def _series() -> list[dict[str, Any]]:
    return [{"month": f"2026-0{m}", "in": 0, "out": 5_000_00, "net": -5_000_00, "complete": True} for m in (1, 2, 3)]


def test_two_weaknesses_are_one_sentence() -> None:
    reasons = balance_reasons(_opening("2 satır bakiye zincirinin dışında kaldı; bakiye bu satırları doğrulamıyor"))
    thin = [r for r in reasons if r["code"] == "thin_proof"]
    assert len(thin) == 1
    assert thin[0]["text"] == (
        "Bakiye zayıf kanıta dayanıyor (2 satır bakiye zincirinin dışında kaldı; bakiye bu satırları doğrulamıyor)"
    )


def test_every_surface_says_the_opening_once() -> None:
    block = compute_runway(_opening("a satır dışında kaldı; b doğrulanmıyor"), {"monthly_series": _series()}, "TRY")
    forecast: dict[str, Any] = {"scenarios": {"base": {"runway_months": block["runway_months"]}}, "runway": block}
    for where, text in {
        "message": block["message"],
        "briefing line": runway_line(block),
        "display text": runway_for_display(forecast).text(),
    }.items():
        assert text.count(OPENING_SENTENCE) == 1, (where, text)
        assert "a satır dışında kaldı; b doğrulanmıyor" in text, (where, text)


def test_one_weakness_reads_as_before() -> None:
    reasons = balance_reasons(_opening("yalnızca 2 bakiye adımıyla doğrulandı"))
    assert [r["text"] for r in reasons if r["code"] == "thin_proof"] == [
        "Bakiye zayıf kanıta dayanıyor (yalnızca 2 bakiye adımıyla doğrulandı)"
    ]
