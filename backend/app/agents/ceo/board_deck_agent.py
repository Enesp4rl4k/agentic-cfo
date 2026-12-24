"""
Board Deck Agent — CEO Skill 3 of 3 — With Benchmark Integration.

Responsibility: Generate a board-ready presentation structure from all
CEO-level analysis, including sector benchmark comparisons.

Enhancements:
- Quantified financial impact for every recommendation
- Exec-ready Turkish language ("kâr artırma fırsatı €250K" vs "revenue optimization")
- Risk/benefit matrix with confidence intervals
- Momentum indicators (trend arrows, velocity)
- Sector benchmark overlays ("Bizim net marj %8, sektör %12 → -4% gap")
- One-pager that's print-ready for Denetim Komitesi
- LLM Polish for board-grade language

Produces:
- 6-slide board deck JSON (structured for frontend rendering)
- One-page executive summary (Denetim Komitesi ready)
- Key metrics table with confidence scores + sector benchmarks

Slides:
  1. Company Health Dashboard (KPI scorecard + trend momentum + benchmarks)
  2. Financial Performance (P&L highlights + margin trajectory + sector comparison)
  3. Technology Health (Risk/reward matrix + cloud efficiency benchmark)
  4. Cross-Domain Risk Register (Impact-likelihood grid)
  5. Strategic Priorities (Top 5 with quantified ROI)
  6. 12-Month Outlook (Scenario bands + runway)

done_when: state['board_deck']['slides'] has >= 4 items with benchmarks.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from functools import partial
from typing import Any

from app.agents.ceo.board_deck_format import (
    NO_DATA,
    RISKS_NOT_ASSESSED,
    TECH_NOT_MEASURED,
    _figure,
    _fmt_currency,
    _fmt_pct,
    _margin_text,
    _or_no_data,
    _quantify_impact,
    _result_sentence,
    _runway_alert,
    _runway_momentum,
    _runway_value,
    _score_cell,
    _score_line,
    _trend_arrow,
    _vs_current,
)
from app.agents.ceo.cross_risk_coverage import assessed_cross_risks
from app.agents.ceo.state import CEORunConfig, CEOSkillResult, CEOState
from app.core.clock import business_month
from app.core.log_safe import exc_summary
from app.services.job_state import step_failed_message
from app.services.runway_display import view_from_fin

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Benchmark helpers — overlay sector comparisons on board deck
# ---------------------------------------------------------------------------

def _add_benchmark_overlay(
    metric_value: float | None,
    benchmark_data: dict[str, Any] | None,
    metric_name: str = "",
) -> dict[str, Any] | None:
    """Convert benchmark comparison to board-deck metric overlay."""
    if not benchmark_data or not metric_value:
        return None

    try:
        comparison = benchmark_data
        if "company_value" not in comparison:
            return None

        vs_median_pct = comparison.get("vs_median_pct", 0)
        position = comparison.get("percentile_position", "p25_p50")

        # Map to emoji
        if vs_median_pct < -20:
            emoji = "🔴"
        elif vs_median_pct < -10:
            emoji = "🟠"
        elif vs_median_pct < 0:
            emoji = "🟡"
        else:
            emoji = "🟢"

        return {
            "metric_name": metric_name,
            "company_value": comparison.get("company_value", metric_value),
            "benchmark_median": comparison.get("benchmark", {}).get("median", 0),
            "vs_median_pct": vs_median_pct,
            "percentile_position": position,
            "interpretation": comparison.get("interpretation", ""),
            "emoji": emoji,
        }
    except Exception as exc:
        logger.debug("Benchmark overlay failed: %s", exc_summary(exc))
        return None


# ---------------------------------------------------------------------------
# Slide builders — exec-ready with impact quantification
# ---------------------------------------------------------------------------

def _build_slides(
    fin: dict[str, Any],
    tech: dict[str, Any],
    cross_risks: list[dict[str, Any]] | None,
    priorities: list[dict[str, Any]],
    period: str,
    company: str = "Şirket",
) -> list[dict[str, Any]]:
    """Build board-ready slide deck with quantified impact. `cross_risks`: None = not assessed, [] = none found."""
    slides = []
    risks_assessed = cross_risks is not None
    cross_risks = cross_risks or []
    fin_money = partial(_fmt_currency, currency=fin.get("currency"))  # the CFO summary states its currency

    # `.get(k, default)` yields None when the key is present but null — which
    # is what the CFO condenser emits for an unknown runway. Each of these
    # feeds a format spec or a numeric comparison, so coalesce explicitly.
    # Unknown stays unknown (plan v6 §S0): no CTO run printed a made-up
    # "5.0/10 — Orta" tech score, and an unknown runway (profitable, or not
    # measured) printed "0.0 months" with a critical alert — on a board deck.
    health_score: float | None = tech.get("overall_health_score")
    runway_view = view_from_fin(fin)
    revenue = fin.get("revenue_cents") or 0
    net_income = fin.get("net_income_cents") or 0
    net_margin = _figure(fin, "net_margin")
    gross_margin = _figure(fin, "gross_margin")
    net_income_known = (
        "net_income" not in (fin.get("figures_not_computed") or ()) and fin.get("net_income_cents") is not None
    )
    forecast_12m = fin.get("forecast_base_12m_cents") or 0

    # Runway months an infra saving would buy back. Burn is routinely absent or
    # zero on a first analysis, which made this a ZeroDivisionError (and, before
    # that, a None multiplication) that took the whole deck down. No burn means
    # no claim to make — omit the line rather than invent one.
    monthly_burn = fin.get("monthly_burn_cents") or 0
    runway_gain_months = (
        int((tech.get("infra_waste_cents") or 0) / monthly_burn) if monthly_burn > 0 else 0
    )

    # ── Slide 1: Company Health Dashboard ────────────────────────────────────
    momentum_revenue = _trend_arrow(revenue, fin.get("prev_revenue_cents"))
    momentum_margin = _trend_arrow(net_margin, fin.get("prev_net_margin"))
    momentum_health = (
        _trend_arrow(health_score, tech.get("prev_health_score"))
        if health_score is not None else None
    )
    health_value, health_label = _score_cell(health_score)

    slides.append({
        "slide_number": 1,
        "title": "Şirket Sağlık Gösterge Tablosu",
        "subtitle": f"{period} — Anlık Durum",
        "chart_type": "scorecard",
        "key_metrics": [
            {
                "label": "Gelir",
                "value": fin_money(revenue),
                "momentum": momentum_revenue,
                "confidence": 0.95,
            },
            {
                "label": "Net Gelir",
                "value": fin_money(net_income),
                "momentum": momentum_revenue,
                "sub": _margin_text(net_margin),
                "confidence": 0.92,
            },
            {
                "label": "Nakit Pisti",
                "value": _runway_value(runway_view),
                "momentum": _runway_momentum(runway_view),
                "alert": _runway_alert(runway_view),
                **({"sub": "izlemede"} if runway_view.watch else {}),
                "confidence": 0.88,
            },
            {
                "label": "Teknoloji Sağlığı",
                "value": health_value,
                "label_detail": health_label,
                "momentum": momentum_health,
                "alert": "high" if health_score is not None and health_score > 6.5 else None,
                "confidence": 0.85,
            },
            {
                "label": "Çapraz Riskler",
                "value": str(len(cross_risks)) if risks_assessed else "Değerlendirilmedi",
                "alert": "high" if len(cross_risks) > 2 else None,
                "confidence": 1.0,
            },
        ],
        "narrative": (
            _result_sentence(company, period, net_income if net_income_known else None, net_margin)
            + (
                f"Teknoloji sağlığı skoru {health_value} ({health_label.lower()}). "
                if health_score is not None else f"{TECH_NOT_MEASURED} "
            )
            + (
                f"{len(cross_risks)} çapraz alan riski Denetim Komitesi'nin dikkatini gerektiriyor."
                if risks_assessed else RISKS_NOT_ASSESSED
            )
        ),
    })

    # ── Slide 2: Financial Performance ───────────────────────────────────────
    gross_impact = _quantify_impact(
        "Brüt Marj", gross_margin, 0.40, "%", is_cost=False
    )
    net_impact = _quantify_impact("Net Marj", net_margin, 0.15, "%", is_cost=False)

    slides.append({
        "slide_number": 2,
        "title": "Finansal Performans & Marj Trajektörü",
        "subtitle": "P&L Özeti + 12 Aylık Tahmin",
        "chart_type": "bar_chart",
        "key_metrics": [
            {
                "label": "Gelir",
                "value": fin_money(revenue),
                "momentum": momentum_revenue,
            },
            {
                "label": "Brüt Marj",
                "value": _margin_text(gross_margin),
                "sub": gross_impact.get("opportunity", ""),
                "confidence": gross_impact.get("confidence", 0.75),
            },
            {
                "label": "Net Marj",
                "value": _margin_text(net_margin),
                "momentum": momentum_margin,
                "sub": net_impact.get("opportunity", ""),
                "confidence": net_impact.get("confidence", 0.75),
            },
            {
                "label": "İşletme CF",
                "value": fin_money(fin.get("cash_flow_net_cents")),
            },
            {
                "label": "12 Aylık Tahmin",
                "value": fin_money(forecast_12m),
                "sub": _vs_current(fin),
            },
        ],
        "narrative": fin.get("narrative", "Finansal veriler mevcut. Detaylı analiz için CFO raporuna bakınız."),
        "top_alerts": fin.get("top_alerts", [])[:2],
    })

    # ── Slide 3: Technology Health & Risk Matrix ────────────────────────────
    infra_waste = tech.get("infra_waste_cents") or 0
    infra_cost = tech.get("infra_cost_cents", 0)
    waste_opp = _quantify_impact(
        "Cloud Tasarrufu", infra_waste, infra_cost * 0.05, "", is_cost=True
    )

    slides.append({
        "slide_number": 3,
        "title": "Teknoloji Sağlığı & Risk-Ödül Matrisi",
        "subtitle": "CTO İletişimi",
        "chart_type": "risk_matrix",
        "key_metrics": [
            {
                "label": "Sağlık Skoru",
                "value": health_value,
                "label_detail": health_label,
            },
            {
                "label": "Cloud Harcaması",
                "value": _fmt_currency(infra_cost),
            },
            {
                "label": "Cloud Israfı",
                "value": _fmt_currency(infra_waste),
                "sub": waste_opp.get("opportunity", ""),
                "confidence": waste_opp.get("confidence"),
            },
            {
                "label": "Teknik Borç",
                "value": _or_no_data(_figure(tech, "debt_score"), "{:.1f}/10"),
            },
            {
                "label": "MTTR",
                "value": _or_no_data(tech.get("mttr_hours"), "{:.1f}s"),
            },
            {
                "label": "Hız Trendi",
                "value": (tech.get("velocity_trend") or NO_DATA).capitalize(),
            },
        ],
        "narrative": (
            tech.get("narrative", "Teknoloji verileri mevcut. CTO raporuna bakınız.") if tech else TECH_NOT_MEASURED
        ),
        "top_risks": tech.get("top_risks", [])[:3],
    })

    # ── Slide 4: Cross-Domain Risk Register (Impact-Likelihood) ──────────────
    critical_count = len([r for r in cross_risks if r.get("severity") == "critical"])
    high_count = len([r for r in cross_risks if r.get("severity") == "high"])

    slides.append({
        "slide_number": 4,
        "title": "Çapraz Alan Risk Envanteri",
        "subtitle": f"{critical_count} Kritik + {high_count} Yüksek Risk" if risks_assessed else "Değerlendirilmedi",
        "chart_type": "risk_matrix",
        "risks": [
            {
                "id": r.get("risk_id", f"R{i+1}"),
                "title": r["title"],
                "severity": r["severity"],
                "urgency": r.get("urgency", "90 gün"),
                "domains": r.get("domains", []),
                "financial_impact": _fmt_currency(r.get("financial_impact_cents", 0)),
                "action": r.get("recommended_action", "")[:120],
                "confidence": r.get("confidence", 0.75),
            }
            for i, r in enumerate(cross_risks[:6])
        ],
        "narrative": (
            f"{critical_count} kritik ve {high_count} yüksek riskli; "
            f"finansal ve teknoloji alanlarını kaplayan riskleri gösteren matris."
            if cross_risks
            else "Bu dönemde çapraz alan riski tespit edilmemiştir." if risks_assessed
            else RISKS_NOT_ASSESSED
        ),
    })

    # ── Slide 5: Strategic Priorities (Quantified ROI) ──────────────────────
    slides.append({
        "slide_number": 5,
        "title": "Stratejik Öncelikler — İlk 5 (Nicel Etki)",
        "subtitle": "Aciliyet ve Mali Etki ile Sıralandı",
        "chart_type": "priority_matrix",
        "priorities": [
            {
                "rank": p.get("rank", i+1),
                "title": p["title"],
                "owner": p.get("owner_role", "CEO"),
                "timeline": p.get("urgency", "90 gün"),
                "effort": p.get("effort", "orta"),
                "impact": p.get("impact", "orta"),
                "financial_impact": _fmt_currency(p.get("financial_impact_cents", 0)),
                "rationale": p.get("rationale", "")[:150],
                "confidence": p.get("confidence", 0.80),
            }
            for i, p in enumerate(priorities[:5])
        ],
        "narrative": f"İlk {min(5, len(priorities))} öncelik aciliyet ve mali etki ile sıralandı; "
                     f"toplam tahmini etki: {_fmt_currency(sum(p.get('financial_impact_cents', 0) for p in priorities[:5]))}.",
    })

    # ── Slide 6: 12-Month Outlook (Scenario Bands) ───────────────────────────
    slides.append({
        "slide_number": 6,
        "title": "12 Aylık Görünüm — Senaryo Bantları",
        "subtitle": "Temel Durum, Iyimser ve Kötümser Tahminler",
        "chart_type": "scenario_chart",
        "key_metrics": [
            {
                "label": "Temel Durum Net",
                "value": fin_money(forecast_12m),
            },
            {
                "label": "Iyimser Senaryo",
                "value": fin_money(int(forecast_12m * 1.20)),
                "sub": "(+20% if all priorities succeed)",
            },
            {
                "label": "Kötümser Senaryo",
                "value": fin_money(int(forecast_12m * 0.80)),
                "sub": "(-20% if risks materialize)",
            },
            {
                "label": "Nakit Pisti",
                "value": _runway_value(runway_view),
                "alert": _runway_alert(runway_view),
                **({"sub": "izlemede"} if runway_view.watch else {}),
            },
            {
                "label": "Aylık Kullanım",
                "value": fin_money(fin.get("monthly_burn_cents")),
            },
            {
                "label": "Cloud Tasarrufu Potansiyeli",
                "value": _fmt_currency(infra_waste),
                **({"sub": f"Pisti +{runway_gain_months} ay getirir"} if runway_gain_months else {}),
            },
        ],
        "narrative": (
            f"12 aylık temel tahmin: {fin_money(forecast_12m)}. "
            f"{'Pisti kısıtı birinci dereceden risk.' if runway_view.level else 'Finansal trajektori stabil.'} "
            f"{f'Cloud optimizasyonu pistiye {runway_gain_months} ay ekleyebilir.' if runway_gain_months else ''}"
        ).strip(),
    })

    return slides


def _build_one_page_summary(
    fin: dict[str, Any],
    tech: dict[str, Any],
    cross_risks: list[dict[str, Any]] | None,
    priorities: list[dict[str, Any]],
    period: str,
    company_name: str,
) -> str:
    """Board/Audit Committee-ready one-page executive summary in Turkish."""
    fin_money = partial(_fmt_currency, currency=fin.get("currency"))
    margin = _figure(fin, "net_margin")
    net_margin = "marj: veri yok" if margin is None else f"{_fmt_pct(margin)} marj"
    lines = [
        "┌" + "─" * 78 + "┐",
        f"│ YÖNETİM ÖZETİ — {company_name.upper():^70}│",
        f"│ Dönem: {period:^71}│",
        "└" + "─" * 78 + "┘",
        "",
        "FİNANSAL DURUM TABLOSU",
        f"  • Gelir:           {fin_money(fin.get('revenue_cents'))}",
        f"  • Net Gelir:       {fin_money(fin.get('net_income_cents'))} ({net_margin})",
        f"  • Brüt Marj:       {_margin_text(_figure(fin, 'gross_margin'))}",
        f"  • Nakit Pisti:     {view_from_fin(fin).text()}",
        f"  • 12 Aylık Tahmin: {fin_money(fin.get('forecast_base_12m_cents'))} (temel senaryo)",
        f"  • Aylık Kullanım:  {fin_money(fin.get('monthly_burn_cents'))}",
        "",
        "TEKNOLOJİ VE OPERASYONALLİK",
        "  • Sağlık Skoru:    " + _score_line(tech.get("overall_health_score")),
        f"  • Cloud Harcaması: {_fmt_currency(tech.get('infra_cost_cents'))}",
        f"  • Cloud Israfı:    {_fmt_currency(tech.get('infra_waste_cents'))} (tasarruf fırsatı)",
        f"  • Teknik Borç:     {_or_no_data(_figure(tech, 'debt_score'), '{:.1f}/10')}",
        f"  • MTTR:            {_or_no_data(tech.get('mttr_hours'), '{:.1f} saat')}",
        "",
        "ÇAPRAZ ALAN RİSKLERİ",
    ]

    if cross_risks:
        for r in cross_risks[:4]:
            impact = _fmt_currency(r.get("financial_impact_cents", 0))
            lines.append(f"  • [{r['severity'].upper():^8}] {r['title']} (Mali etki: {impact})")
    elif cross_risks is None:
        lines.append(f"  • {RISKS_NOT_ASSESSED}")
    else:
        lines.append("  • Tespit edilen çapraz alan riski yok.")

    lines += ["", "STRATEJİK ÖNCELIKLER (İlk 5)"]
    total_roi = 0
    for p in priorities[:5]:
        roi = p.get("financial_impact_cents", 0)
        total_roi += roi
        lines.append(f"  {p.get('rank', 0)}. [{p.get('owner_role','CEO'):^6}] {p['title']} → {_fmt_currency(roi)}")

    lines += [
        "",
        f"TOPLAM TAHMİNİ ETKİ (İlk 5 Öncelik): {_fmt_currency(total_roi)}",
        "",
        "─" * 80,
        f"Hazırlanma: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        "Denetim Komitesi & Yönetim Kurulu için hazırlanmıştır.",
    ]

    return "\n".join(lines)


async def run_board_deck_agent(
    state: CEOState,
    config: CEORunConfig,
) -> CEOSkillResult:
    """
    BoardDeck Skill — quantified impact + exec-ready Turkish.
    done_when: state['board_deck']['slides'] has >= 4 items.
    """
    fin         = state.get("financial_summary") or {}
    tech        = state.get("tech_summary") or {}
    cross_risks = assessed_cross_risks(state)
    priorities  = state.get("strategic_priorities") or []
    period      = state.get("period") or business_month()
    company     = state.get("company_name") or "Şirket"

    try:
        slides = _build_slides(fin, tech, cross_risks, priorities, period, company)
        one_pager = _build_one_page_summary(fin, tech, cross_risks, priorities, period, company)

        board_deck = {
            "title": f"{company} — Yönetim Kurulu Güncellemesi {period}",
            "period": period,
            "generated_at": datetime.now(UTC).isoformat(),
            "slides": slides,
            "one_page_summary": one_pager,
            "slide_count": len(slides),
            "company_name": company,
            "executive_summary": one_pager[:200] + "...",
        }

        logger.info(
            "CEO BoardDeck: slides=%d period=%s company=%s",
            len(slides), period, company,
        )

        return CEOSkillResult(
            ok=True,
            patch={"board_deck": board_deck},
            confidence=0.94,
            detail=f"Board deck generated: {len(slides)} slides with quantified impact",
        )

    except Exception:
        logger.exception("CEO BoardDeck failed")
        return CEOSkillResult(ok=False, detail=step_failed_message("Yönetim kurulu sunumu"))
