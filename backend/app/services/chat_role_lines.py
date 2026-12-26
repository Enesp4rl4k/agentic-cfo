"""What the chat prompt states about the CTO, CMO, COO, CHRO and risk results: measured figures, or "Veri yok".

A figure nobody measured is said to be missing, so the model does not guess one; a measured zero is stated as it is.
These roles state no currency, so their amounts are bare and say so.
"""
from __future__ import annotations

from typing import Any

from app.core.currency_totals import fmt_amount
from app.services.agent_figures import (
    NO_DATA,
    marketing_figures,
    people_figures,
    risk_level,
    risk_score,
    sla_breach_rate,
)
from app.services.cloud_waste import waste_amount
from app.services.tech_risk import tech_score

_BARE = " (para birimi belirtilmemiş)"


def _line(label: str, value: float | None, text: str) -> str:
    return f"{label}: {NO_DATA if value is None else text.format(value)}"


def _money(label: str, cents: float | None, note: str = "") -> str:
    return f"{label}: {NO_DATA if cents is None else fmt_amount(cents / 100, None) + _BARE + note}"


def _percent(label: str, ratio: float | None) -> str:
    return _line(label, None if ratio is None else ratio * 100, "%{:.1f}")


def cto_lines(cto: dict[str, Any]) -> list[str]:
    summary, infra = cto.get("cto_summary") or {}, cto.get("infra") or {}
    if not summary and not infra:
        return []
    waste, waste_is = waste_amount(infra)
    return [
        "=== CTO — TEKNOLOJİ ===",
        # 0 good, 10 bad: the CTO score counts problems.
        _line("Teknoloji Risk Skoru (0 iyi, 10 kötü)", tech_score(summary), "{:.1f}/10"),
        _money("Bulut Maliyeti (fatura dönemi toplamı)", infra.get("total_cost_cents")),
        _money(f"İsraf ({waste_is})", waste if infra.get("waste_estimate_cents") is not None else None),
        *(f"  • Hızlı Kazanım: {w.get('action', '')}" for w in (summary.get("quick_wins") or [])[:2]),
        "",
    ]


def cmo_lines(cmo: dict[str, Any]) -> list[str]:
    summary, figures = cmo.get("cmo_summary") or {}, marketing_figures(cmo)
    return [
        "=== CMO — PAZARLAMA ===",
        _line("Pazarlama Skoru (0 iyi, 10 kötü)", summary.get("overall_marketing_score"), "{:.1f}/10"),
        _line("ROAS", figures.roas, "{:.2f}x"),
        _money("CAC", figures.cac_cents),
        _line("LTV/CAC", figures.ltv_cac, "{:.2f}x"),
        "",
    ]


def coo_lines(coo: dict[str, Any]) -> list[str]:
    return [
        "=== COO — OPERASYON ===",
        _line("Operasyon Skoru (0 iyi, 10 kötü)", (coo.get("coo_summary") or {}).get("overall_ops_score"), "{:.1f}/10"),
        _percent("SLA İhlal Oranı", sla_breach_rate(coo)),
        "",
    ]


def chro_lines(chro: dict[str, Any]) -> list[str]:
    figures = people_figures(chro)
    return [
        "=== CHRO — İNSAN KAYNAKLARI ===",
        _line("İK Sağlık Skoru", figures.health_score, "{:.1f}/10"),
        _line("Toplam Çalışan", figures.headcount, "{:.0f}"),
        _line("Ayrılan", figures.departures, "{:.0f} kişi (listenin dönemi bilinmiyor; yıllık oran değildir)"),
        _money("Ortalama Maaş", figures.avg_salary_cents),
        "",
    ]


def risk_lines(risk: dict[str, Any]) -> list[str]:
    top = (risk.get("risk_summary") or {}).get("top_risks") or []
    return [
        "=== RİSK ===",
        _line("Risk Skoru (0 iyi, 10 kötü)", risk_score(risk), "{:.1f}/10"),
        f"Risk Duruşu: {risk_level(risk) or NO_DATA}",
        *(f"  • [{str(r.get('severity', '?')).upper()}] {r.get('title') or r.get('message') or ''}" for r in top[:2]),
        "",
    ]
