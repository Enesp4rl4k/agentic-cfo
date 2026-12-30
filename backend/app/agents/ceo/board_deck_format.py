"""How the board deck writes a figure: money, percentages, scores, and "no data" for what nobody computed."""
from __future__ import annotations

from typing import Any

from app.core.currency_totals import fmt_compact
from app.services.cloud_waste import tech_waste_amount
from app.services.runway_display import RunwayView
from app.services.velocity_trend import MIN_TREND_SPRINTS


def _fmt_currency(cents: int | None, currency: str | None = None) -> str:
    """Format money for a slide: labelled with the currency the figure is in, bare when none is stated."""
    if cents is None or cents == 0:
        return "—"
    return fmt_compact(cents / 100, currency)


def _impact_text(item: dict[str, Any]) -> str:
    """The amount behind a risk or a priority with what it is: "50K (aylık gider)"."""
    money, basis = _fmt_currency(item.get("financial_impact_cents")), item.get("financial_impact_basis")
    return f"{money} ({basis})" if basis and money != "—" else money


def _waste_text(tech: dict[str, Any]) -> str:
    """The cloud waste with its period and the assumption it rests on."""
    cents, basis = tech_waste_amount(tech)
    return _impact_text({"financial_impact_cents": cents, "financial_impact_basis": basis})


def _cloud_cost_text(tech: dict[str, Any]) -> str:
    monthly = tech.get("infra_cost_monthly_cents")
    return _impact_text(
        {"financial_impact_cents": tech.get("infra_cost_cents"), "financial_impact_basis": "fatura dönemi toplamı"}
        if monthly is None else {"financial_impact_cents": monthly, "financial_impact_basis": "aylık"})


def _impacts_sentence(priorities: list[dict[str, Any]]) -> str:
    """The amounts one by one. A monthly expense, a period's loss and a waste are not parts of one total."""
    named = [f"{p['title']}: {_impact_text(p)}" for p in priorities if p.get("financial_impact_cents")]
    if not named:
        return ""
    return f" Tutarlar: {'; '.join(named)}. Türleri ve dönemleri farklı olduğu için toplanmaz."


def _fmt_pct(value: float | None, show_sign: bool = False) -> str:
    """Format percentage with optional sign."""
    if value is None:
        return "—"
    sign = f"{'+' if value > 0 else ''}" if show_sign else ""
    return f"{sign}{value*100:.1f}%"


NO_DATA = "Veri yok"
TECH_NOT_MEASURED = "Teknoloji sağlığı ölçülmedi (CTO verisi yok)."
RISKS_NOT_ASSESSED = "Çapraz alan riskleri değerlendirilmedi (yeterli veri yok)."
FINANCE_NOT_AVAILABLE = "Finansal veri yok (CFO verisi yok)."


def _figure(summary: dict[str, Any], name: str) -> float | None:
    """A figure of a condensed summary; None when nobody computed it (the condensers store 0 there and name it)."""
    if name in (summary.get("figures_not_computed") or ()):
        return None
    value: float | None = summary.get(name)
    return value


def _or_no_data(value: float | None, text: str) -> str:
    """`text` is a format string for the value: "{:.1f}/10"."""
    return NO_DATA if value is None else text.format(value)


def _velocity_value(tech: dict[str, Any]) -> str:
    """The trend that was computed, else why there is none."""
    trend, count = tech.get("velocity_trend"), tech.get("sprints_analyzed")
    if trend:
        return str(trend).capitalize()
    if count is not None and count < MIN_TREND_SPRINTS:
        return f"Yeterli sprint yok ({count}/{MIN_TREND_SPRINTS})"
    return NO_DATA


def _margin_text(margin: float | None) -> str:
    return NO_DATA if margin is None else _fmt_pct(margin)


def _result_sentence(company: str, period: str, net_income: float | None, net_margin: float | None) -> str:
    """Slide 1's opening: an uncomputed result is neither a positive nor a negative one."""
    if net_income is None:
        return f"{company} {period} döneminin net sonucu hesaplanmadı (veri yok). "
    sign = "pozitif" if net_income > 0 else "negatif"
    margin = "net marj: veri yok" if net_margin is None else f"{_fmt_pct(net_margin)} net marj"
    return f"{company} {period} döneminde {sign} finansal performans gösteriyor ({margin}). "


def _outlook_sentence(fin: dict[str, Any], forecast_text: str, view: RunwayView) -> str:
    """Slide 6: the forecast and what the runway says about it. "Stable" needs both to have been computed."""
    if not fin:
        return FINANCE_NOT_AVAILABLE
    known = "forecast_base_12m" not in (fin.get("figures_not_computed") or ()) and (
        fin.get("forecast_base_12m_cents") is not None
    )
    said = f"12 aylık temel tahmin: {forecast_text if known else 'veri yok'}."
    if view.level:
        return f"{said} Pisti kısıtı birinci dereceden risk."
    return f"{said} Finansal trajektori stabil." if known and view.months is not None else said


def _trend_arrow(current: float | None, previous: float | None) -> str:
    """Return momentum emoji: ↑ (up), ↓ (down), → (flat)."""
    if current is None or previous is None:
        return "→"
    delta = current - previous
    if delta > 0.02:
        return "↑"  # Up
    elif delta < -0.02:
        return "↓"  # Down
    return "→"  # Flat


def _score_cell(score: float | None) -> tuple[str, str]:
    """("3.5/10", label) for a measured tech score; ("—", "Ölçülmedi") otherwise."""
    if score is None:
        return "—", "Ölçülmedi"
    return f"{score:.1f}/10", _health_label(score)


def _runway_momentum(view: RunwayView) -> str | None:
    """Arrow for a measured runway; None when it is unknown (no claim)."""
    if view.months is None:
        return None
    return "↓" if view.in_sight else "→"


def _runway_alert(view: RunwayView) -> str | None:
    """The runway's own class (`runway.level_for_months`, critical only when proven); None when it has none —
    never a made-up alarm."""
    return view.severity


def _runway_value(view: RunwayView) -> str:
    if view.months is None:
        return "Sınır yok / ölçülmedi"
    return view.short() if view.gone else f"{view.months:.1f} ay"


def _score_line(score: float | None) -> str:
    value, label = _score_cell(score)
    return f"{value} ({label.lower()})"


def _health_label(score: float) -> str:
    """Exec-ready health labels."""
    if score <= 2.5:
        return "Sağlıklı (Optimal)"
    elif score <= 5:
        return "Orta (Dikkat)"
    elif score <= 7.5:
        return "Risk Altında (Acil)"
    return "Kritik (İşletme Riski)"


def _quantify_impact(
    metric_name: str,
    current: float | None,
    target: float | None,
    unit: str = "",
    is_cost: bool = False,
) -> dict[str, Any]:
    """
    Quantify impact: the gap between current and target.
    Returns: {"gap": float, "opportunity": str, "confidence": float}
    """
    unit_s = f" {unit}" if unit else ""
    if current is None or target is None:
        return {"gap": 0.0, "opportunity": "Veri yetersiz", "confidence": 0.0}

    gap = abs(target - current)
    direction = "azalması" if is_cost else "artırması"
    noun = "Tasarruf" if is_cost else "Fırsat"

    if gap >= 1_000_000:
        opp = f"{noun}: {gap/1_000_000:.1f}M{unit_s} {direction}"
        conf = 0.85
    elif gap >= 100_000:
        opp = f"{noun}: {gap/1_000:.0f}K{unit_s} {direction}"
        conf = 0.80
    elif gap >= 10_000:
        opp = f"{noun}: {gap:.0f}{unit_s} {direction}"
        conf = 0.75
    else:
        opp = f"Marjinal iyileştirme (<{gap:.0f}{unit_s})"
        conf = 0.60

    return {"gap": gap, "opportunity": opp, "confidence": conf}
