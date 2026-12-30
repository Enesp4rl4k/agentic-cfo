"""
Multi-Domain Counterfactual Engine

Tek bir aksiyonun (ornegin "5 kisi ise al") tum C-Suite domain'lerine
etkisini birlesik olarak hesaplar.

Fark: CounterfactualEngine sadece CFO boyutunda hesaplar.
Bu engine CFO + CHRO + CTO + CMO etkilerini ayni anda gosterir.

Desteklenen aksiyonlar:
  headcount_change   -- ise alim veya kadro azaltimi
  marketing_invest   -- pazarlama yatirimi artisi/azaltisi
  tech_investment    -- teknoloji/altyapi yatirimi

Bir yanitta TEK net etki vardir: finans (cfo) satiri. Diger alanlar ayni geliri ve gideri baska
acidan anlatir; tutarlari yeniden toplanmaz, `financial_impact_try` onlarda bostur (None).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.services.counterfactual_engine import (
    SIDE_NOT_COMPUTED,
    CounterfactualInputsMissing,
    monthly_basis,
    period_opex,
    tl,
)

logger = logging.getLogger(__name__)

COUNTED_IN_FINANCE = "Tutarı finans satırında; ikinci kez toplanmaz."

# Assumed effect of one person on development speed and on revenue, by role: the model's, not the company's.
_ROLE_VELOCITY = {"engineer": 0.15, "sales": 0.05, "ops": 0.08, "general": 0.10}
_ROLE_REVENUE = {"engineer": 0.08, "sales": 0.20, "ops": 0.05, "general": 0.10}


def _rounded(value: float | None, digits: int | None = None) -> float | None:
    return None if value is None else round(value, digits)


@dataclass
class DomainEffect:
    domain: str
    label: str
    impact_score: float
    financial_impact_try: float | None    # only the finance line holds the net effect
    key_metrics: dict[str, Any]
    risks: list[str]
    opportunities: list[str]
    timeline_months: float
    financial_note: str | None = None


@dataclass
class MultidomainScenario:
    name: str
    multiplier: float | None
    domain_effects: list[DomainEffect]
    net_financial_impact_try: float | None    # None = not computed, `not_computed_reason` says why
    overall_score: float | None
    recommendation: str | None
    not_computed_reason: str | None = None


@dataclass
class MultidomainCFResult:
    action_type: str
    action_description: str
    action_params: dict[str, Any]
    scenarios: list[MultidomainScenario]
    base_scenario: MultidomainScenario
    executive_summary: str
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_type":        self.action_type,
            "action_description": self.action_description,
            "action_params":      self.action_params,
            "scenarios": [
                {
                    "name":                     s.name,
                    "multiplier":               s.multiplier,
                    "net_financial_impact_try": _rounded(s.net_financial_impact_try),
                    "overall_score":            _rounded(s.overall_score, 2),
                    "recommendation":           s.recommendation,
                    "not_computed_reason":      s.not_computed_reason,
                    "domain_effects": [
                        {
                            "domain":               e.domain,
                            "label":                e.label,
                            "impact_score":         round(e.impact_score, 2),
                            "financial_impact_try": _rounded(e.financial_impact_try),
                            "financial_note":       e.financial_note,
                            "key_metrics":          e.key_metrics,
                            "risks":                e.risks,
                            "opportunities":        e.opportunities,
                            "timeline_months":      round(e.timeline_months, 1),
                        }
                        for e in s.domain_effects
                    ],
                }
                for s in self.scenarios
            ],
            "executive_summary": self.executive_summary,
            "confidence":        round(self.confidence, 2),
        }


class MultidomainCounterfactual:
    """
    CFO + CHRO + CTO + CMO birlesik aksiyon analizi.

    Kullanim:
        engine = MultidomainCounterfactual(pnl=..., chro_data=..., cto_data=..., cmo_data=...)
        result = engine.analyze_headcount_change(delta=5, avg_monthly_salary_try=45000)
    """

    SGK_RATE = 0.225

    def __init__(
        self,
        pnl:       dict[str, Any] | None = None,
        cashflow:  dict[str, Any] | None = None,
        forecast:  dict[str, Any] | None = None,
        chro_data: dict[str, Any] | None = None,
        cto_data:  dict[str, Any] | None = None,
        cmo_data:  dict[str, Any] | None = None,
        coo_data:  dict[str, Any] | None = None,
    ) -> None:
        self.pnl       = pnl or {}
        self.cashflow  = cashflow or {}
        self.forecast  = forecast or {}
        self.chro_data = chro_data or {}
        self.cto_data  = cto_data or {}
        self.cmo_data  = cmo_data or {}
        self.coo_data  = coo_data or {}

        # A figure the company's data does not carry is missing (None / absent), never a constant:
        # `_need` refuses to compute from it.
        self.absent: set[str] = set()
        revenue = self.pnl.get("revenue")
        if revenue is None:
            self.absent.add("gelir")
        # Totals become monthly amounts by the months they cover; an unknown count is named by `_need`.
        self.basis = monthly_basis(self.pnl, self.cashflow)
        self.monthly_revenue = float(revenue or 0) / 100 / self.basis.divisor
        self.monthly_opex    = float(period_opex(self.pnl) or 0) / 100 / self.basis.divisor
        self.net_margin      = self.pnl.get("net_margin")
        headcount = self.chro_data.get("total_headcount")
        self.headcount: float | None = float(headcount) if headcount else None
        salary = self.chro_data.get("avg_monthly_salary_try")
        self.avg_salary: float | None = float(salary) if salary else None
        roas = self.cmo_data.get("overall_roas")
        self.monthly_roas: float | None = float(roas) if roas else None

        base_sc = (self.forecast.get("scenarios") or {}).get("base") or {}
        self.runway_months = base_sc.get("runway_months")

    def _need(self, *names: str) -> None:
        missing = [n for n in names if n in self.absent] + list(self.basis.missing)
        if missing:
            raise CounterfactualInputsMissing(missing)

    def _build_scenarios(self, effects: list[DomainEffect], action_desc: str, horizon_months: int) -> list[MultidomainScenario]:
        """The computed result between two empty sides (no fixed optimistic / pessimistic multiplier).

        The net is the finance line's alone: the other domains describe the same money.
        """
        net = sum(e.financial_impact_try for e in effects if e.financial_impact_try is not None)
        overall = sum(e.impact_score for e in effects) / max(1, len(effects)) * 10
        if overall > 3 and net > 0:
            rec = f"{action_desc} onerilir. Net etki {tl(net)} ({horizon_months} ay)."
        elif overall > 0:
            rec = f"{action_desc} dikkatli degerlendirilmeli."
        else:
            rec = f"{action_desc} su an icin yuksek risk tasiyor."
        return [
            MultidomainScenario("iyimser", None, [], None, None, None, SIDE_NOT_COMPUTED),
            MultidomainScenario("baz", 1.0, effects, net, overall, rec),
            MultidomainScenario("kotumser", None, [], None, None, None, SIDE_NOT_COMPUTED),
        ]

    def analyze_headcount_change(
        self,
        delta: int,
        avg_monthly_salary_try: float | None = None,
        productivity_gain_pct: float | None = None,
        onboarding_months: int = 2,
        horizon_months: int = 12,
        role_type: str = "general",
    ) -> MultidomainCFResult:
        """Personel degisimi -- CFO + CHRO + CTO + CMO birlesik analizi."""
        salary = avg_monthly_salary_try or self.avg_salary
        missing = []
        if "gelir" in self.absent:
            missing.append("gelir")
        if salary is None:
            missing.append("ortalama maaş (girin veya İK verisi yükleyin)")
        if self.headcount is None:
            missing.append("mevcut çalışan sayısı")
        missing += self.basis.missing
        if missing:
            raise CounterfactualInputsMissing(missing)
        assert salary is not None and self.headcount is not None
        monthly_cost = delta * salary * (1 + self.SGK_RATE)
        annual_cost  = monthly_cost * horizon_months
        ramp = max(0.0, (horizon_months - onboarding_months)) / horizon_months

        vel_boost = _ROLE_VELOCITY[role_type]
        rev_boost = _ROLE_REVENUE[role_type]

        # CFO
        rev_gain = self.monthly_revenue * rev_boost * ramp * abs(delta) * horizon_months
        cfo_net  = (rev_gain - abs(annual_cost)) * (1 if delta > 0 else -1)
        cfo_score = max(-1.0, min(1.0, cfo_net / max(1, abs(annual_cost))))
        cfo_effect = DomainEffect(
            domain="cfo", label="Finansal Etki",
            impact_score=cfo_score,
            financial_impact_try=round(cfo_net),
            key_metrics={
                "annual_cost_try":   round(abs(annual_cost)),
                "revenue_gain_try":  round(rev_gain),
                "net_impact_try":    round(cfo_net),
                "payback_months":    round(abs(annual_cost) / max(1, rev_gain / horizon_months), 1),
            },
            risks=[
                "Verimlilik ramp-up beklenenden uzun surebilir",
                f"varsayım: bu rol için gelir etkisi %{rev_boost * 100:.0f} (model katsayısı, şirket verisi değil)",
            ],
            opportunities=["Dogru kisi alimi revenue'yu ongoruden fazla artirir"],
            timeline_months=float(onboarding_months),
        )

        # CHRO
        if delta > 0:
            culture_risk = min(1.0, delta / max(1, self.headcount) * 5)
            chro_score   = 0.6 - culture_risk * 0.4
            chro_risks   = [
                "Kulturel uyum riski: yeni kisiler ekip dinamigini degistirebilir",
                f"Onboarding yuku: mevcut ekip {onboarding_months} ay daha az uretken olabilir",
            ]
            chro_opps = ["Yeni bakis acilari", "Cross-training firsati"]
        else:
            chro_score = max(-1.0, delta / max(1, self.headcount) * 3)
            chro_risks = ["Survivor syndrome -- kalan ekip morali dusebilir", "Attrition zincir olabilir"]
            chro_opps  = ["Organizasyonel verimlilik artisi mumkun"]

        chro_effect = DomainEffect(
            domain="chro", label="Insan Kaynaklari Etkisi",
            impact_score=chro_score,
            financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={
                "headcount_delta": delta,
                "new_total":       self.headcount + delta,
            },
            risks=chro_risks, opportunities=chro_opps,
            timeline_months=float(onboarding_months),
        )

        # CTO
        tech_score = vel_boost * (1 if delta > 0 else -1) * ramp
        cto_effect = DomainEffect(
            domain="cto", label="Teknoloji & Velocity Etkisi",
            impact_score=tech_score,
            financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={
                "velocity_change_pct": round(vel_boost * abs(delta) * 100, 1),
                "tech_health_delta":   round(tech_score * 2, 1),
            },
            risks=[] if delta > 0 else ["Teknik borc birikimi hizlanabilir"],
            opportunities=["Sprint kapasitesi artar"] if delta > 0 else [],
            timeline_months=float(onboarding_months + 1),
        )

        # CMO
        sales_mult = 2.0 if role_type == "sales" else 0.2
        cmo_rev    = self.monthly_revenue * rev_boost * sales_mult * ramp * abs(delta) * horizon_months
        cmo_score  = min(1.0, cmo_rev / max(1, abs(annual_cost)) * 0.5) * (1 if delta > 0 else -0.5)
        cmo_effect = DomainEffect(
            domain="cmo", label="Pazarlama & Buyume Etkisi",
            impact_score=cmo_score,
            financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={"cac_impact_pct": round((1 - ramp * rev_boost * abs(delta) * 0.1) * 100 - 100, 1)},
            risks=[] if delta > 0 else ["Satis kapasitesi azalir"],
            opportunities=["Pipeline kapasitesi artar"] if role_type == "sales" and delta > 0 else [],
            timeline_months=float(onboarding_months + 2),
        )

        base_effects = [cfo_effect, chro_effect, cto_effect, cmo_effect]
        scenarios    = self._build_scenarios(base_effects, f"{delta:+d} kisi", horizon_months)
        base_sc      = scenarios[1]
        sign = "+" if delta > 0 else ""
        summary = (
            f"{sign}{delta} kisi {'ise alim' if delta > 0 else 'kadro azaltimi'} analizi. "
            f"{horizon_months} aylik net etki (tahmini) {tl(cfo_net)}. "
            f"Hesapta kullanılan maaş {tl(salary)}/ay. "
            f"Kişi başına gelir etkisi %{rev_boost * 100:.0f} modelin varsayımıdır, şirket verisi değildir. "
            f"{self.basis.note}."
        )
        return MultidomainCFResult(
            action_type="headcount_change",
            action_description=f"{sign}{delta} kisi, {tl(salary)}/ay, rol: {role_type}",
            action_params={
                "delta": delta, "avg_monthly_salary_try": salary,
                "productivity_gain_pct": productivity_gain_pct,
                "onboarding_months": onboarding_months,
                "horizon_months": horizon_months, "role_type": role_type,
            },
            scenarios=scenarios, base_scenario=base_sc,
            executive_summary=summary,
            confidence=0.80 if self.monthly_revenue > 0 else 0.55,
        )

    def analyze_marketing_investment(
        self,
        monthly_increase_try: float,
        expected_roas: float,
        horizon_months: int = 12,
    ) -> MultidomainCFResult:
        """Pazarlama yatirimi artisinin cok boyutlu etkisi. `expected_roas` is the user's assumption."""
        annual_invest    = monthly_increase_try * horizon_months
        expected_revenue = annual_invest * expected_roas
        cfo_net          = expected_revenue - annual_invest

        cfo_effect = DomainEffect(
            domain="cfo", label="Finansal Etki",
            impact_score=max(-1.0, min(1.0, cfo_net / max(1, annual_invest))),
            financial_impact_try=round(cfo_net),
            key_metrics={
                "annual_investment_try": round(annual_invest),
                "expected_revenue_try":  round(expected_revenue),
                "net_roas":              round(expected_roas, 2),
                "payback_months":        round(annual_invest / max(1, expected_revenue / horizon_months), 1),
            },
            risks=["ROAS hedefine ulasilamamasi durumunda nakit etkisi"],
            opportunities=["Pazar payi artisi", "Brand awareness yatirimi"],
            timeline_months=2.0,
        )
        cmo_score = min(1.0, (expected_roas - 1.0) / 3.0)
        cmo_effect = DomainEffect(
            domain="cmo", label="Pazarlama Performansi",
            impact_score=cmo_score,
            financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={
                "roas_target":    round(expected_roas, 2),
                "current_roas":   round(self.monthly_roas, 2) if self.monthly_roas is not None else None,
                "monthly_budget": round(monthly_increase_try),
            },
            risks=["Kanal doygunlugu ROAS'i dusebilir"],
            opportunities=["Olcekleme firsati"],
            timeline_months=1.5,
        )
        # The added revenue against the company's own over the same months; unknown when that is not known.
        own_revenue = None if self.absent or self.basis.missing else self.monthly_revenue * horizon_months
        coo_effect = DomainEffect(
            domain="coo", label="Operasyonel Kapasite",
            impact_score=0.3, financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={
                "demand_risk": None if own_revenue is None else "orta" if expected_revenue > own_revenue * 0.3 else "dusuk",
            },
            risks=["Artan musteri talebi kapasiteyi zorlayabilir"],
            opportunities=["Verimlilik olcegini artirma firsati"],
            timeline_months=3.0,
        )
        base_effects = [cfo_effect, cmo_effect, coo_effect]
        scenarios    = self._build_scenarios(base_effects, f"Pazarlama {tl(monthly_increase_try)}/ay", horizon_months)
        base_sc      = scenarios[1]
        summary = (
            f"Aylik {tl(monthly_increase_try)} pazarlama yatirimi. "
            f"Hedef ROAS {expected_roas:g}x (varsayımınız), beklenen gelir {tl(expected_revenue)}. "
            f"Net etki: {tl(cfo_net)} ({horizon_months} ay; beklenen gelir − harcama, ürün maliyeti dahil değil)."
        )
        return MultidomainCFResult(
            action_type="marketing_investment",
            action_description=f"Pazarlama: +{tl(monthly_increase_try)}/ay, hedef ROAS {expected_roas}x",
            action_params={"monthly_increase_try": monthly_increase_try, "expected_roas": expected_roas, "horizon_months": horizon_months},
            scenarios=scenarios, base_scenario=base_sc,
            executive_summary=summary, confidence=0.70,
        )

    def analyze_tech_investment(
        self,
        one_time_invest_try: float,
        velocity_gain_pct: float,
        monthly_ops_increase_try: float = 0.0,
        horizon_months: int = 12,
    ) -> MultidomainCFResult:
        """Teknoloji/altyapi yatiriminin cok boyutlu etkisi. `velocity_gain_pct` is the user's assumption."""
        self._need("gelir")
        total_cost    = one_time_invest_try + monthly_ops_increase_try * horizon_months
        revenue_up    = self.monthly_revenue * velocity_gain_pct * horizon_months
        cfo_net       = revenue_up - total_cost

        cfo_effect = DomainEffect(
            domain="cfo", label="Finansal Etki",
            impact_score=max(-1.0, min(1.0, cfo_net / max(1, total_cost))),
            financial_impact_try=round(cfo_net),
            key_metrics={
                "total_investment_try": round(total_cost),
                "revenue_upside_try":   round(revenue_up),
                "payback_months":       round(total_cost / max(1, revenue_up / horizon_months), 1),
            },
            risks=["Yatirim geri donusu beklenenden uzun surebilir"],
            opportunities=["Operasyonel maliyet azalimi mumkun"],
            timeline_months=2.0,
        )
        cto_effect = DomainEffect(
            domain="cto", label="Teknoloji Sagligi & Velocity",
            impact_score=min(1.0, velocity_gain_pct * 3),
            financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={
                "velocity_gain_pct":    round(velocity_gain_pct * 100, 1),
                "tech_debt_reduction":  round(velocity_gain_pct * 50, 1),
            },
            risks=["Entegrasyon riski -- migration suresi uzayabilir"],
            opportunities=["Teknik borc azalir", "Gelistirme hizi artar"],
            timeline_months=3.0,
        )
        coo_effect = DomainEffect(
            domain="coo", label="Operasyonel Verimlilik",
            impact_score=0.5, financial_impact_try=None, financial_note=COUNTED_IN_FINANCE,
            key_metrics={"sla_improvement": "orta-yuksek"},
            risks=["Gecis donemi operasyonel aksakhk riski"],
            opportunities=["Otomasyon artisi", "SLA iyilestirmesi"],
            timeline_months=4.0,
        )
        base_effects = [cfo_effect, cto_effect, coo_effect]
        scenarios    = self._build_scenarios(base_effects, f"Tech yatirim {tl(one_time_invest_try)}", horizon_months)
        base_sc      = scenarios[1]
        summary = (
            f"{tl(one_time_invest_try)} teknoloji yatirimi. "
            f"Beklenen velocity artisi %{velocity_gain_pct*100:g} (varsayımınız). "
            f"Net etki (tahmini): {tl(cfo_net)} ({horizon_months} ay). {self.basis.note}."
        )
        return MultidomainCFResult(
            action_type="tech_investment",
            action_description=f"Tech: {tl(one_time_invest_try)} one-time + {tl(monthly_ops_increase_try)}/ay",
            action_params={
                "one_time_invest_try": one_time_invest_try,
                "monthly_ops_increase_try": monthly_ops_increase_try,
                "velocity_gain_pct": velocity_gain_pct,
                "horizon_months": horizon_months,
            },
            scenarios=scenarios, base_scenario=base_sc,
            executive_summary=summary, confidence=0.65,
        )


def get_multidomain_cf(
    pnl:       dict[str, Any] | None = None,
    cashflow:  dict[str, Any] | None = None,
    forecast:  dict[str, Any] | None = None,
    chro_data: dict[str, Any] | None = None,
    cto_data:  dict[str, Any] | None = None,
    cmo_data:  dict[str, Any] | None = None,
    coo_data:  dict[str, Any] | None = None,
) -> MultidomainCounterfactual:
    return MultidomainCounterfactual(
        pnl=pnl, cashflow=cashflow, forecast=forecast,
        chro_data=chro_data, cto_data=cto_data,
        cmo_data=cmo_data, coo_data=coo_data,
    )
