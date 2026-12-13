"""Narratives reach the page as plain Turkish: no markdown marks, no severity tags, Turkish number format."""
from __future__ import annotations

import asyncio

from app.agents.forecast_agent import NOT_COMPUTED_REASON, _compute_scenarios
from app.core.narrative_text import plain_turkish, severity_label
from app.services.llm_structured import (
    ActionItem,
    PnLNarrative,
    RiskItem,
    _forecast_narrative_template,
    _pnl_narrative_template,
)


def test_markup_is_dropped_and_words_stay() -> None:
    assert plain_turkish("**Önerilen Eylemler:** 1. Kira *pazarlığı* yapın.") == "Önerilen Eylemler: 1. Kira pazarlığı yapın."
    assert plain_turkish("## Başlık\nmetin") == "Başlık\nmetin"


def test_severity_tags_become_turkish_words() -> None:
    assert plain_turkish("• [CRITICAL] Brüt marj düşük") == "• Kritik: Brüt marj düşük"
    assert severity_label("high") == "Yüksek"
    assert severity_label("bilinmeyen") == "bilinmeyen"


def test_english_numbers_become_turkish_and_turkish_ones_stay() -> None:
    assert plain_turkish("₺62,500 gelir, %60.0 marj") == "₺62.500 gelir, %60,0 marj"
    assert plain_turkish("1,234,567.50 USD") == "1.234.567,50 USD"
    assert plain_turkish("₺62.500 ve %60,5") == "₺62.500 ve %60,5"
    assert plain_turkish("2026-11-25, sürüm 1.2.3") == "2026-11-25, sürüm 1.2.3"


def test_pnl_narrative_text_has_no_raw_markup() -> None:
    n = PnLNarrative(
        summary="₺60,000 gelir üzerinden %60.0 net marj.",
        risks=[RiskItem(risk="Marj düşük", severity="critical")],
        actions=[ActionItem(action="Gideri azaltın")],
        benchmark_note="Sektör medyanı ~%35-40.",
    )
    text = n.to_text()
    for raw in ("**", "[CRITICAL]", "₺60,000", "%60.0"):
        assert raw not in text
    assert "Önerilen eylemler:" in text and "Kritik: Marj düşük" in text and "₺60.000" in text


def test_template_narrative_is_turkish_formatted() -> None:
    pnl = {"revenue": 6_000_000, "gross_margin": 0.6, "net_margin": 0.6, "ebitda_margin": 0.6,
           "net_income": 3_600_000, "currency": "TRY", "opex": {}}
    text = _pnl_narrative_template(pnl).to_text()
    assert "₺60.000" in text and "%60,0" in text and "%60.0" not in text and "**" not in text


def test_forecast_with_no_month_is_not_computed_not_zero() -> None:
    scenarios = _compute_scenarios({"monthly_series": []}, {}, None)
    for s in scenarios.values():
        assert s["computed"] is False and s["not_computed_reason"] == NOT_COMPUTED_REASON
    text = _forecast_narrative_template({"scenarios": scenarios}).to_text()
    assert "hesaplanmadı" in text
    for risk_word in ("negatif", "sürdürülebilirlik", "₺0", "zorluk"):
        assert risk_word not in text


def test_forecast_with_months_is_computed() -> None:
    series = [{"month": f"2026-0{i}", "in": 100_000, "out": 60_000, "net": 40_000, "complete": True} for i in (1, 2, 3)]
    scenarios = _compute_scenarios({"monthly_series": series}, {}, None)
    assert all(s["computed"] for s in scenarios.values())


def test_live_forecast_narrative_skips_the_model_when_nothing_was_projected() -> None:
    from app.services import llm_structured as ls

    class _S:
        openai_api_key = "sk-real-looking-key-123456789012345678901234"

    scenarios = _compute_scenarios({"monthly_series": []}, {}, None)

    async def boom(**_: object) -> None:
        raise AssertionError("the model must not be asked to comment on a projection that was not made")

    orig = ls._structured
    ls._structured = boom  # type: ignore[assignment]
    try:
        out = asyncio.run(ls.get_forecast_narrative({"scenarios": scenarios}, _S()))
    finally:
        ls._structured = orig  # type: ignore[assignment]
    assert "hesaplanmadı" in out.to_text()


def test_months_and_alert_numbers_are_turkish() -> None:
    assert plain_turkish("Net nakit akışı negatif: -₺3,500.00 (2026-11 dahil, 2026-11-25 değil)") == (
        "Net nakit akışı negatif: -₺3.500,00 (Kasım 2026 dahil, 2026-11-25 değil)"
    )
