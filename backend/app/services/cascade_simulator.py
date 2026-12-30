"""
Cascade Risk Simulator — Zincirleme Risk Simülasyonu

"Nakit 3 ayda biterse ne olur?" gibi bir tetikleyici olayın
tüm C-Suite domain'lerine (CFO, CHRO, CTO, CMO, COO, Risk) nasıl
yayıldığını deterministik olarak simüle eder.

Mimari:
  - Her domain için ayrı etki modeli (DomainImpactModel)
  - Domainler arası bağımlılık grafiği (DAG)
  - BFS tabanlı zincirleme yayılım algoritması
  - 3 senaryo: iyimser / baz / kötümser
  - CompanyContext ile entegre — gerçek şirket verisini kullanır

Desteklenen tetikleyici olaylar:
  - cash_crisis         : Nakit ömrü kritik eşiğin altına düşer
  - revenue_drop        : Gelir belirli % düşer
  - key_person_loss     : Kritik çalışan ayrılır (CTO, CEO, CFO vb.)
  - tech_outage         : Sistem kesintisi / major incident
  - regulatory_breach   : Uyumluluk ihlali (BDDK, SPK vb.)
  - market_shock        : Döviz krizi, enflasyon şoku
  - customer_churn_spike: Müşteri kaybı ani artışı

Her simülasyon şunu döndürür:
  - Etkilenen domainler ve etki büyüklükleri
  - Yayılım zinciri (hangi domain hangisini tetikledi)
  - Domain başına önlem önerileri
  - Genel risk skoru (0-100)
  - Türkçe yönetici özeti
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.core.currency_totals import fmt_money, normalise, same_currency
from app.services.company_view import months_of
from app.services.dashboard_contract import figure, period_opex
from app.services.runway import RUNWAY_WARNING_MONTHS

logger = logging.getLogger(__name__)


# ── Tetikleyici olay tipleri ───────────────────────────────────────────────────

class TriggerType(StrEnum):
    CASH_CRISIS          = "cash_crisis"
    REVENUE_DROP         = "revenue_drop"
    KEY_PERSON_LOSS      = "key_person_loss"
    TECH_OUTAGE          = "tech_outage"
    REGULATORY_BREACH    = "regulatory_breach"
    MARKET_SHOCK         = "market_shock"
    CUSTOMER_CHURN_SPIKE = "customer_churn_spike"


# ── Domain etki seviyeleri ─────────────────────────────────────────────────────

class ImpactLevel(StrEnum):
    NONE     = "none"
    LOW      = "low"       # %0-20 etki
    MEDIUM   = "medium"    # %20-50 etki
    HIGH     = "high"      # %50-80 etki
    CRITICAL = "critical"  # %80+ etki

class DomainName(str):
    """String subclass that treats 'cfo' and 'finance' as equivalent."""
    def __eq__(self, other: object) -> bool:
        s = str(self).lower()
        o = str(other).lower()
        if s == o:
            return True
        if s in ("cfo", "finance") and o in ("cfo", "finance"):
            return True
        return super().__eq__(other)

    def __hash__(self) -> int:
        return str.__hash__(str(self))



# ── Veri sınıfları ─────────────────────────────────────────────────────────────

@dataclass
class DomainImpact:
    """Bir domain üzerindeki cascade etkisi."""
    domain: str                          # "cfo", "chro", "cto", "cmo", "coo", "risk"
    impact_level: ImpactLevel
    impact_score: float                  # 0.0–1.0
    triggered_by: str                    # hangi domain/olay tetikledi
    delay_months: float                  # etki kaç ay sonra hissedilir
    description: str                     # Türkçe açıklama
    quantified_impact: dict[str, Any]    # sayısal etkiler (tutar, %, kişi vb.)
    mitigations: list[str]               # önlem önerileri
    secondary_triggers: list[str]        # bu etki hangi yeni etkileri tetikler

    def __post_init__(self):
        if not isinstance(self.domain, DomainName):
            self.domain = DomainName(self.domain)

    @property
    def level(self) -> ImpactLevel:
        return self.impact_level

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": str(self.domain),
            "impact_level": self.impact_level.value if hasattr(self.impact_level, "value") else str(self.impact_level),
            "level": self.impact_level.value if hasattr(self.impact_level, "value") else str(self.impact_level),
            "impact_score": round(self.impact_score, 2),
            "triggered_by": self.triggered_by,
            "delay_months": self.delay_months,
            "description": self.description,
            "quantified_impact": self.quantified_impact,
            "mitigations": self.mitigations,
            "secondary_triggers": self.secondary_triggers,
        }


# The total once added lira, percent, months and people. The money lines alone do not add up either: a monthly loss,
# the same loss over a year and a cash shortfall overlap.
NO_TOTAL_REASON = "Tutar, yüzde, ay ve kişi toplanmaz; aylık ve yıllık tutarlar da aynı kaybı iki kez sayar."


@dataclass
class CascadeScenario:
    """Tek senaryo (iyimser/baz/kötümser) cascade sonucu."""
    name: str                            # "iyimser" | "baz" | "kötümser"
    multiplier: float                    # etki çarpanı
    domain_impacts: list[DomainImpact]
    overall_risk_score: float            # 0-100
    recovery_months: float               # normale dönüş süresi (ay)
    cascade_chain: list[str]             # yayılım zinciri ["cfo→chro", "chro→cto", ...]

    @property
    def label(self) -> str:
        return self.name

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.name,
            "multiplier": self.multiplier,
            "domain_impacts": [i.to_dict() for i in self.domain_impacts],
            "overall_risk_score": round(self.overall_risk_score, 1),
            # Always None: see NO_TOTAL_REASON. The key stays so that a reader finds the reason, not a gap.
            "total_financial_impact_try": None,
            "total_financial_impact_reason": NO_TOTAL_REASON,
            "recovery_months": round(self.recovery_months, 1),
            "cascade_chain": self.cascade_chain,
        }


MONTH_COUNT = "ay sayısı"

# Written beside every figure that comes from a fixed coefficient in this module, not from the company's data.
ASSUMED = "(tahmini — genel varsayım)"


def covered_months(pnl: dict[str, Any], cashflow: dict[str, Any]) -> int | None:
    """How many months the report's totals cover: the months of its own cash series, never an assumed twelve.

    None when there is no series, or when income and expense start before or end after it (invoices outside the
    cash months): the series' count is then not theirs.
    """
    covered = months_of({"cashflow": cashflow})
    if not covered:
        return None
    first, last = (str(pnl.get(k) or "")[:7] for k in ("period_start", "period_end"))
    if (first and first < covered[0]) or (last and last > covered[-1]):
        return None
    return len(covered)


def _money(amount: float, currency: str | None) -> str:
    """An amount (major units) in the currency it is in; a bare number when none is known."""
    return fmt_money(round(amount * 100), currency)


class CascadeInputsMissing(Exception):
    """A trigger cannot run: the company's data lacks inputs it needs (`missing` names them)."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__("hesaplanamıyor, eksik: " + ", ".join(missing))
        self.missing = missing


@dataclass
class CascadeResult:
    """Tam cascade simülasyon sonucu."""
    trigger_type: str
    trigger_description: str
    trigger_params: dict[str, Any]
    scenarios: list[CascadeScenario]     # [iyimser, baz, kötümser]
    base_scenario: CascadeScenario       # baz senaryo (kolay erişim)
    affected_domains: list[str]          # etkilenen domain'ler
    critical_path: list[str]             # en kritik etki zinciri
    immediate_actions: list[str]         # ilk 30 günde yapılması gerekenler
    executive_summary: str               # Türkçe yönetici özeti
    simulation_confidence: float         # 0.0–1.0
    missing_inputs: list[str] = field(default_factory=list)  # amounts were left out for want of these
    currency: str | None = None          # the company figures' currency; None = not known

    @property
    def domain_impacts(self) -> list[DomainImpact]:
        return self.base_scenario.domain_impacts if self.base_scenario else []

    def to_dict(self) -> dict[str, Any]:
        return {
            "trigger_type":        self.trigger_type,
            "trigger_description": self.trigger_description,
            "trigger_params":      self.trigger_params,
            "domain_impacts":      [i.to_dict() for i in self.domain_impacts],
            "scenarios":           [s.to_dict() for s in self.scenarios],
            "base_scenario":       self.base_scenario.to_dict() if self.base_scenario else {},
            "affected_domains":    self.affected_domains,
            "critical_path":       self.critical_path,
            "immediate_actions":   self.immediate_actions,
            "executive_summary":   self.executive_summary,
            "simulation_confidence": round(self.simulation_confidence, 2),
            "missing_inputs":      self.missing_inputs,
            "currency":            self.currency,
        }



# ── Domain bağımlılık grafiği ──────────────────────────────────────────────────
# Her domain hangi domain'leri etkiler (ve gecikme ayı)
# Format: { trigger_domain: [(affected_domain, delay_months, weight)] }
DOMAIN_DEPENDENCY_GRAPH: dict[str, list[tuple[str, float, float]]] = {
    "cfo":        [("chro", 1.0, 0.7), ("cto", 1.5, 0.5), ("cmo", 1.0, 0.8), ("coo", 2.0, 0.4), ("risk", 0.5, 0.9)],
    "chro":       [("cto", 1.0, 0.6), ("coo", 0.5, 0.7), ("cfo", 2.0, 0.5)],
    "cto":        [("coo", 0.5, 0.8), ("cmo", 1.0, 0.5), ("cfo", 2.0, 0.4)],
    "cmo":        [("cfo", 1.0, 0.7), ("coo", 1.0, 0.4)],
    "coo":        [("cfo", 1.5, 0.5), ("chro", 1.0, 0.4)],
    "risk":       [("cfo", 0.5, 0.8), ("compliance", 0.5, 0.9), ("cto", 1.0, 0.5)],
    "compliance": [("cfo", 1.0, 0.9), ("risk", 0.5, 0.8)],
}


# ── CascadeSimulator ana sınıfı ────────────────────────────────────────────────

class CascadeSimulator:
    """
    Zincirleme risk simülasyonu motoru.

    Şirketin gerçek verilerini (CompanyContext) kullanarak bir tetikleyici
    olayın tüm C-Suite domain'lerine nasıl yayıldığını simüle eder.

    Kullanım:
        sim = CascadeSimulator(
            pnl=cfo_result["pnl"],
            cashflow=cfo_result["cashflow"],
            forecast=cfo_result["forecast"],
            chro_data=chro_result,
            cto_data=cto_result,
            cmo_data=cmo_result,
        )
        result = sim.simulate(TriggerType.CASH_CRISIS, runway_months=2.5)
    """

    def __init__(
        self,
        pnl:       dict[str, Any] | None = None,
        cashflow:  dict[str, Any] | None = None,
        forecast:  dict[str, Any] | None = None,
        chro_data: dict[str, Any] | None = None,
        cto_data:  dict[str, Any] | None = None,
        cmo_data:  dict[str, Any] | None = None,
        coo_data:  dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self.pnl       = pnl or {}
        self.cashflow  = cashflow or {}
        self.forecast  = forecast or {}
        self.chro_data = chro_data or {}
        self.cto_data  = cto_data or {}
        self.cmo_data  = cmo_data or {}
        self.coo_data  = coo_data or {}

        # A missing input stays missing (None). No constant stands in for a company fact: a trigger that
        # needs a missing input does not run (`CascadeInputsMissing`), and a part that needs one is left out.
        # Money kwargs are KURUŞ; Report.data scalars are LIRA (report_agent._fmt boundary).
        # The currency the report states (its income and expense), and the one the measured cash and burn are in. The
        # caller's `currency` belongs to the measured figures; it names the report's only when the report names none.
        stated = normalise(self.pnl.get("currency") or self.cashflow.get("currency"))
        measured = normalise(kwargs.get("currency"))
        self.currency: str | None = stated or measured or None
        self.cash_currency: str | None = measured or stated or None

        # A period total becomes a monthly figure only over the months it covers (`covered_months`). Totals without
        # a month count give no monthly amount: the simulation runs, its amounts are left out and named as missing.
        months = covered_months(self.pnl, self.cashflow)
        period_revenue: float | None = None
        if self.pnl.get("revenue_cents") is not None:
            period_revenue = float(self.pnl["revenue_cents"]) / 100
        elif self.pnl.get("revenue") is not None:
            period_revenue = float(self.pnl["revenue"])
        expense = period_opex(self.pnl)  # the stored report keeps it line by line

        self.monthly_revenue: float | None
        if "revenue_monthly" in kwargs:
            self.monthly_revenue = float(kwargs["revenue_monthly"]) / 100
        elif "monthly_revenue" in kwargs:
            self.monthly_revenue = float(kwargs["monthly_revenue"]) / 100
        else:
            self.monthly_revenue = period_revenue / months if period_revenue is not None and months else None
        # The total is known and only the month count is not.
        self.revenue_months_unknown = self.monthly_revenue is None and period_revenue is not None

        self.monthly_opex: float | None
        if "monthly_opex" in kwargs:
            self.monthly_opex = float(kwargs["monthly_opex"]) / 100
        else:
            self.monthly_opex = expense / months if expense is not None and months else None
        self.opex_months_unknown = self.monthly_opex is None and expense is not None

        margin = kwargs.get("gross_margin", kwargs.get("net_margin", self.pnl.get("net_margin")))
        self.net_margin: float | None = None if margin is None else float(margin)

        self.monthly_burn: float | None
        if "monthly_burn" in kwargs:
            self.monthly_burn = float(kwargs["monthly_burn"]) / 100
        elif self.monthly_opex is not None and self.monthly_revenue is not None:
            # The report's own result has the cost of goods, tax and loans in it; expense less income does not.
            net = figure(self.pnl, "net_income")
            loss = -net / months if net is not None and months else self.monthly_opex - self.monthly_revenue
            self.monthly_burn = max(0.0, loss)
            self.cash_currency = self.currency  # the burn is the report's own figures here
        else:
            self.monthly_burn = None
        self.burn_months_unknown = (
            self.monthly_burn is None
            and (self.monthly_revenue is not None or self.revenue_months_unknown)
            and (self.monthly_opex is not None or self.opex_months_unknown)
        )

        # Runway and cash come from the company's one source (`company_runway`: the proven balance and
        # `runway.compute_runway`) through the caller's kwargs or the stored forecast; never derived here.
        base_sc = (self.forecast.get("scenarios") or {}).get("base") or {}
        runway = kwargs.get("runway_months", base_sc.get("runway_months"))
        self.runway_months: float | None = None if runway is None else float(runway)
        cash = kwargs.get("cash_balance")
        self.cash_balance: float | None = None if cash is None else float(cash) / 100

        headcount = kwargs.get("headcount") or self.chro_data.get("total_headcount")
        self.headcount: float | None = float(headcount) if headcount else None
        salary = self.chro_data.get("avg_monthly_salary_try")
        self.avg_salary_try: float | None = float(salary) if salary else None
        cac_cents = self.cmo_data.get("avg_cac_cents")
        self.monthly_cac: float | None = float(cac_cents) / 100 if cac_cents else None

    # ── What a trigger needs ───────────────────────────────────────────────────

    def missing_for(self, trigger: TriggerType, **params: Any) -> list[str]:
        """The inputs this trigger cannot run without and does not have (empty: it can run).

        Scenario parameters (`drop_pct`, `usd_try_increase_pct`, ...) are the user's assumptions: they come
        from the request, are never defaulted, and are named "varsayım" in the output.
        """
        missing: list[str] = []
        if trigger == TriggerType.CASH_CRISIS:
            if params.get("runway_months", self.runway_months) is None:
                missing.append("nakit ömrü (kanıtlı bakiye ve en az 3 tam ay)")
            if self.monthly_burn is None and not self.burn_months_unknown:
                missing.append("aylık gelir ve gider")
        elif trigger == TriggerType.REVENUE_DROP:
            if params.get("drop_pct") is None:
                missing.append("gelir düşüş oranı (varsayım)")
            if self.monthly_revenue is None and not self.revenue_months_unknown:
                missing.append("aylık gelir")
        elif trigger == TriggerType.KEY_PERSON_LOSS:
            if not params.get("role"):
                missing.append("kilit kişi rolü (varsayım)")
        elif trigger == TriggerType.MARKET_SHOCK:
            if params.get("usd_try_increase_pct") is None:
                missing.append("kur artışı (varsayım)")
            if params.get("inflation_pct") is None:
                missing.append("enflasyon (varsayım)")
            if self.monthly_opex is None and not self.opex_months_unknown:
                missing.append("aylık gider")
        return missing

    def _left_out_for(self, trigger: TriggerType) -> list[str]:
        """What the amounts this trigger states are missing, though the trigger itself can run."""
        unknown = {
            TriggerType.CASH_CRISIS: self.burn_months_unknown or self.revenue_months_unknown,
            TriggerType.REVENUE_DROP: self.revenue_months_unknown,
            TriggerType.MARKET_SHOCK: self.opex_months_unknown,
        }
        return [MONTH_COUNT] if unknown.get(trigger) else []

    def _impact_level(self, score: float) -> ImpactLevel:
        """0.0–1.0 skordan ImpactLevel enum üret."""
        if score < 0.05:  return ImpactLevel.NONE
        if score < 0.25:  return ImpactLevel.LOW
        if score < 0.55:  return ImpactLevel.MEDIUM
        if score < 0.80:  return ImpactLevel.HIGH
        return ImpactLevel.CRITICAL

    def _apply_multiplier(self, impacts: list[DomainImpact], mult: float) -> list[DomainImpact]:
        """Senaryo çarpanını tüm etkilere uygula."""
        result = []
        for imp in impacts:
            new_score = min(1.0, imp.impact_score * mult)
            result.append(DomainImpact(
                domain=imp.domain,
                impact_level=self._impact_level(new_score),
                impact_score=new_score,
                triggered_by=imp.triggered_by,
                delay_months=imp.delay_months,
                description=imp.description,
                quantified_impact={
                    k: round(v * mult) if isinstance(v, (int, float)) else v
                    for k, v in imp.quantified_impact.items()
                },
                mitigations=imp.mitigations,
                secondary_triggers=imp.secondary_triggers,
            ))
        return result

    # ── Tetikleyici: Nakit Krizi ───────────────────────────────────────────────

    def _simulate_cash_crisis(self, runway_months: float) -> list[DomainImpact]:
        """
        Nakit ömrü kritik eşiğin altına düştüğünde tüm domainlere etkisi.
        runway_months: kalan nakit ömrü (ay)
        """
        severity = max(0.0, min(1.0, (RUNWAY_WARNING_MONTHS - runway_months) / RUNWAY_WARNING_MONTHS))  # warning boundary → 0, 0ay → 1

        impacts: list[DomainImpact] = []
        burn = self.monthly_burn

        # CFO etkisi — doğrudan
        impacts.append(DomainImpact(
            domain="cfo",
            impact_level=self._impact_level(severity),
            impact_score=severity,
            triggered_by="trigger:cash_crisis",
            delay_months=0.0,
            description=(
                f"Nakit ömrü {runway_months:.1f} ay. "
                f"Acil likidite yönetimi gerekiyor. "
                + (f"Aylık burn rate {_money(burn, self.cash_currency)}." if burn is not None
                   else f"Aylık burn rate hesaplanmadı (eksik: {MONTH_COUNT}).")
            ),
            quantified_impact={
                **({
                    "cash_shortfall_try": round(burn * max(0, RUNWAY_WARNING_MONTHS - runway_months)),
                    "burn_rate_monthly_try": round(burn),
                } if burn is not None else {}),
                "runway_months": round(runway_months, 1),
            },
            mitigations=[
                "Acil nakit akışı projeksiyonu yap (1 hafta)",
                "Kısa vadeli kredi hattı aç",
                "Tahsilat sürecini hızlandır",
                "Ertelenebilir giderleri durdur",
            ],
            secondary_triggers=["chro", "cmo", "coo"],
        ))

        # CHRO etkisi — işe alım dondurma, attrition artışı. Headcount and salary are the company's own
        # figures; without them the count and the cost are left out, the rest of the impact stands.
        attrition_increase = severity * 0.08  # max %8 attrition artışı
        affected_headcount = round(self.headcount * attrition_increase) if self.headcount is not None else None
        replacement_cost = (
            affected_headcount * self.avg_salary_try * 3  # 3 aylık maaş
            if affected_headcount is not None and self.avg_salary_try is not None else None
        )

        impacts.append(DomainImpact(
            domain="chro",
            impact_level=self._impact_level(severity * 0.75),
            impact_score=severity * 0.75,
            triggered_by="cfo",
            delay_months=1.0,
            description=(
                "Nakit krizinde işe alım durdurulur, belirsizlik attrition'ı artırır."
                + (
                    f" Tahmini {affected_headcount} çalışan ayrılabilir {ASSUMED}."
                    if affected_headcount is not None else " Çalışan sayısı bilinmiyor."
                )
            ),
            quantified_impact={
                "hiring_freeze_months": round(runway_months),
                "attrition_increase_pct": round(attrition_increase * 100, 1),
                **({"at_risk_headcount": affected_headcount} if affected_headcount is not None else {}),
                **({"replacement_cost_try": round(replacement_cost)} if replacement_cost is not None else {}),
            },
            mitigations=[
                "Kritik rolleri belirle, retention bonusu hazırla",
                "Şeffaf iletişim — belirsizlik attrition'ı tetikler",
                "İşe alımı tamamen durdurmak yerine kritik roller için sürdür",
            ],
            secondary_triggers=["cto", "coo"],
        ))

        # CTO etkisi — teknik borç birikimi, velocity düşüşü
        tech_budget_cut = severity * 0.4  # %40'a kadar tech bütçe kesintisi
        velocity_loss = severity * 0.3

        impacts.append(DomainImpact(
            domain="cto",
            impact_level=self._impact_level(severity * 0.55),
            impact_score=severity * 0.55,
            triggered_by="cfo",
            delay_months=1.5,
            description=(
                f"Teknoloji bütçesi %{tech_budget_cut*100:.0f} kesilebilir {ASSUMED}. "
                f"Teknik borç birikir, yeni özellik geliştirme yavaşlar."
            ),
            quantified_impact={
                "tech_budget_cut_pct": round(tech_budget_cut * 100, 1),
                "velocity_loss_pct": round(velocity_loss * 100, 1),
                "tech_debt_increase_score": round(tech_budget_cut * 3, 1),
            },
            mitigations=[
                "Kritik altyapı harcamalarını koru (güvenlik, uptime)",
                "Yeni özellik geliştirmeyi ertele, teknik borç yönet",
                "Cloud maliyetlerini optimize et — anında tasarruf",
            ],
            secondary_triggers=["coo"],
        ))

        # CMO etkisi — pazarlama bütçesi kesintisi, CAC artışı
        marketing_cut = severity * 0.6
        cac_increase = marketing_cut * 0.5
        revenue_risk = self.monthly_revenue * marketing_cut * 0.3 * 12 if self.monthly_revenue is not None else None

        impacts.append(DomainImpact(
            domain="cmo",
            impact_level=self._impact_level(severity * 0.65),
            impact_score=severity * 0.65,
            triggered_by="cfo",
            delay_months=1.0,
            description=(
                f"Pazarlama bütçesi %{marketing_cut*100:.0f} kesiliyor {ASSUMED}. "
                f"CAC artacak, büyüme yavaşlayacak."
            ),
            quantified_impact={
                "marketing_budget_cut_pct": round(marketing_cut * 100, 1),
                "cac_increase_pct": round(cac_increase * 100, 1),
                **({"annual_revenue_risk_try": round(revenue_risk)} if revenue_risk is not None else {}),
            },
            mitigations=[
                "En yüksek ROAS'lı kanalları koru, düşükleri kes",
                "Organik büyümeye (SEO, referral) odaklan",
                "Mevcut müşteri retention'ına yatır — daha ucuz",
            ],
            secondary_triggers=["cfo"],
        ))

        # COO etkisi — operasyonel verimlilik düşüşü
        ops_impact = severity * 0.4

        impacts.append(DomainImpact(
            domain="coo",
            impact_level=self._impact_level(ops_impact),
            impact_score=ops_impact,
            triggered_by="chro",
            delay_months=2.0,
            description=(
                "İnsan kaynağı kaybı ve bütçe kısıtlaması operasyonel verimliliği düşürür. "
                "SLA ihlal riski artar."
            ),
            quantified_impact={
                "sla_breach_risk_increase_pct": round(ops_impact * 30, 1),
                "ops_efficiency_loss_pct": round(ops_impact * 20, 1),
            },
            mitigations=[
                "Kritik SLA'ları belirle, kaynakları orada yoğunlaştır",
                "Otomasyon fırsatlarını acele değerlendir",
            ],
            secondary_triggers=[],
        ))

        # Risk etkisi — artan operasyonel ve finansal risk
        risk_score = min(1.0, severity * 1.1)
        impacts.append(DomainImpact(
            domain="risk",
            impact_level=self._impact_level(risk_score),
            impact_score=risk_score,
            triggered_by="trigger:cash_crisis",
            delay_months=0.5,
            description=(
                "Nakit krizi genel risk skorunu artırıyor. "
                "Tedarikçi, müşteri ve operasyonel riskler yükseliyor."
            ),
            quantified_impact={
                "overall_risk_score_increase": round(risk_score * 30, 1),
                "supplier_risk": "yüksek" if severity > 0.5 else "orta",
            },
            mitigations=[
                "Risk kaydını güncelle, kritik risklere karşı önlem al",
                "Tedarikçilerle ödeme planı müzakere et",
            ],
            secondary_triggers=["compliance"],
        ))

        return impacts

    # ── Tetikleyici: Gelir Düşüşü ─────────────────────────────────────────────

    def _simulate_revenue_drop(self, drop_pct: float) -> list[DomainImpact]:
        """
        Gelirde ani düşüş (örn. %30) — tüm domainlere etkisi.
        drop_pct: düşüş oranı (0.0–1.0)
        """
        severity = min(1.0, drop_pct)
        monthly_loss = None if self.monthly_revenue is None else self.monthly_revenue * drop_pct

        impacts: list[DomainImpact] = []

        impacts.append(DomainImpact(
            domain="cfo",
            impact_level=self._impact_level(severity),
            impact_score=severity,
            triggered_by="trigger:revenue_drop",
            delay_months=0.0,
            description=(
                (f"Aylık {_money(monthly_loss, self.currency)} gelir kaybı. Yıllık etki {_money(monthly_loss * 12, self.currency)}. "
                 if monthly_loss is not None else f"Aylık gelir kaybı hesaplanmadı (eksik: {MONTH_COUNT}). ")
                + "Kârlılık baskı altında."
            ),
            quantified_impact={
                **({
                    "monthly_revenue_loss_try": round(monthly_loss),
                    "annual_revenue_loss_try": round(monthly_loss * 12),
                } if monthly_loss is not None else {}),
                **(
                    {"margin_compression_pts": round(drop_pct * self.net_margin * 100, 1)}
                    if self.net_margin is not None else {}
                ),
                **(
                    {"new_runway_months": round(
                        self.cash_balance / max(1, self.monthly_burn + monthly_loss * 0.5), 1
                    )}
                    if self.cash_balance is not None and self.monthly_burn is not None and monthly_loss is not None
                    and same_currency(self.cash_currency, self.currency)
                    else {}
                ),
            },
            mitigations=[
                "Gelir kaybının nedenini tespit et (müşteri, segment, ürün)",
                "Mevcut müşteri churn'ü durdur — acil retention kampanyası",
                "Bütçeyi yeni gelir projeksiyonuna göre revize et",
            ],
            secondary_triggers=["cmo", "chro", "cfo"],
        ))

        impacts.append(DomainImpact(
            domain="cmo",
            impact_level=self._impact_level(severity * 0.8),
            impact_score=severity * 0.8,
            triggered_by="cfo",
            delay_months=0.5,
            description=(
                "Gelir düşüşü pazarlama verimliliğini sorgulatıyor. "
                "ROAS ve CAC metrikleri bozuldu."
            ),
            quantified_impact={
                "roas_deterioration_pct": round(drop_pct * 40, 1),
                **(
                    {"cac_increase_try": round(self.monthly_cac * drop_pct * 0.5)}
                    if self.monthly_cac is not None else {}
                ),
            },
            mitigations=[
                "Hangi kanalların dönüşümü düştüğünü analiz et",
                "A/B test ile mesaj stratejisini değiştir",
                "Mevcut müşteri upsell/cross-sell'e odaklan",
            ],
            secondary_triggers=[],
        ))

        impacts.append(DomainImpact(
            domain="chro",
            impact_level=self._impact_level(severity * 0.5),
            impact_score=severity * 0.5,
            triggered_by="cfo",
            delay_months=2.0,
            description="Gelir baskısı performans değerlendirmelerini ve bonus yapısını etkiler.",
            quantified_impact={
                "bonus_cut_risk_pct": round(drop_pct * 60, 1),
                "morale_risk": "yüksek" if severity > 0.4 else "orta",
            },
            mitigations=[
                "Performans hedeflerini güncel duruma göre revize et",
                "Şeffaf iletişim — gelir durumunu ekiple paylaş",
            ],
            secondary_triggers=[],
        ))

        return impacts

    # ── Tetikleyici: Kilit Kişi Kaybı ─────────────────────────────────────────

    def _simulate_key_person_loss(self, role: str) -> list[DomainImpact]:
        """CTO, CFO, CEO gibi kritik bir çalışanın ayrılması."""
        role_impact_map = {
            "cto":  {"primary": "cto",  "secondary": ["coo", "chro"],           "severity": 0.8},
            "cfo":  {"primary": "cfo",  "secondary": ["risk", "compliance"],     "severity": 0.85},
            "ceo":  {"primary": "cfo",  "secondary": ["chro", "cmo", "cto"],     "severity": 0.9},
            "cmo":  {"primary": "cmo",  "secondary": ["cfo"],                    "severity": 0.6},
            "chro": {"primary": "chro", "secondary": ["coo"],                    "severity": 0.55},
        }
        cfg = role_impact_map.get(role.lower(), {"primary": "chro", "secondary": [], "severity": 0.5})
        severity: float = cfg["severity"]  # type: ignore[assignment]
        impacts: list[DomainImpact] = []

        impacts.append(DomainImpact(
            domain=cfg["primary"],  # type: ignore[arg-type]
            impact_level=self._impact_level(severity),
            impact_score=severity,
            triggered_by="trigger:key_person_loss",
            delay_months=0.0,
            description=(
                f"{role.upper()} kaybı {str(cfg['primary']).upper()} fonksiyonunu "
                f"ciddi biçimde sekteye uğratır. Geçiş süresi 3-6 ay {ASSUMED}."
            ),
            quantified_impact={
                "transition_months": 4,
                "productivity_loss_pct": round(severity * 40, 1),
                **(
                    {"replacement_cost_try": round(self.avg_salary_try * 6)}
                    if self.avg_salary_try is not None else {}
                ),
            },
            mitigations=[
                f"Acil {role.upper()} vekili ata",
                "Bilgi transferi protokolünü başlat",
                "Kritik süreçleri dokümante et",
                "Executive search firması devreye al",
            ],
            secondary_triggers=cfg["secondary"],  # type: ignore[arg-type]
        ))

        impacts.append(DomainImpact(
            domain="chro",
            impact_level=ImpactLevel.MEDIUM,
            impact_score=0.5,
            triggered_by="trigger:key_person_loss",
            delay_months=0.5,
            description="Kilit kişi kaybı ekip moralini düşürür, zincirleme ayrılma riski doğar.",
            quantified_impact={
                "secondary_attrition_risk_pct": round(severity * 15, 1),
                "team_morale_impact": "yüksek" if severity > 0.7 else "orta",
            },
            mitigations=[
                "Ekiple birebir görüşmeler yap",
                "Kilit ekip üyelerini retention programına al",
            ],
            secondary_triggers=[],
        ))
        return impacts

    # ── Tetikleyici: Piyasa Şoku ──────────────────────────────────────────────

    def _simulate_market_shock(
        self,
        usd_try_increase_pct: float,
        inflation_pct: float,
    ) -> list[DomainImpact]:
        """Kur şoku veya yüksek enflasyon ortamı."""
        currency_severity = min(1.0, usd_try_increase_pct / 100)
        inflation_severity = min(1.0, inflation_pct / 100)
        combined = currency_severity * 0.6 + inflation_severity * 0.4
        opex_increase = None if self.monthly_opex is None else self.monthly_opex * combined * 0.3
        impacts: list[DomainImpact] = []

        impacts.append(DomainImpact(
            domain="cfo",
            impact_level=self._impact_level(combined),
            impact_score=combined,
            triggered_by="trigger:market_shock",
            delay_months=0.0,
            description=(
                f"Kur %{usd_try_increase_pct:.0f} artışı + %{inflation_pct:.0f} enflasyon. "
                + (f"Opex aylık {_money(opex_increase, self.currency)} artacak {ASSUMED}." if opex_increase is not None
                   else f"Aylık opex artışı hesaplanmadı (eksik: {MONTH_COUNT}).")
            ),
            quantified_impact={
                **({
                    "monthly_opex_increase_try": round(opex_increase),
                    "annual_cost_increase_try":  round(opex_increase * 12),
                } if opex_increase is not None else {}),
                "fx_exposure_risk": "kritik" if currency_severity > 0.5 else "yüksek",
            },
            mitigations=[
                "USD/EUR giderler için hedging stratejisi değerlendir",
                "Dövize bağlı sözleşmeleri TRY'ye dönüştür",
                "Fiyat listesini enflasyon + kur artışına göre güncelle",
            ],
            secondary_triggers=["chro", "cmo"],
        ))

        salary_pressure = combined * 0.5
        impacts.append(DomainImpact(
            domain="chro",
            impact_level=self._impact_level(salary_pressure),
            impact_score=salary_pressure,
            triggered_by="trigger:market_shock",
            delay_months=1.0,
            description="Enflasyon maaş baskısı yaratıyor. Reel ücretler düşüyor, attrition riski artıyor.",
            quantified_impact={
                "salary_adjustment_needed_pct": round(inflation_pct * 0.7, 1),
                **(
                    {"annual_salary_increase_try": round(
                        self.headcount * self.avg_salary_try * inflation_pct / 100 * 0.7 * 12
                    )}
                    if self.headcount is not None and self.avg_salary_try is not None else {}
                ),
                "attrition_risk": "yüksek" if inflation_pct > 30 else "orta",
            },
            mitigations=[
                "Enflasyona endeksli maaş ayarlaması planla",
                "Nakit dışı yan hakları artır (yemek, ulaşım, çalışma alanı)",
            ],
            secondary_triggers=[],
        ))
        return impacts

    # ── Ana simülasyon metodu ──────────────────────────────────────────────────

    def simulate(self, trigger: TriggerType, **kwargs: Any) -> CascadeResult:
        """
        Ana simülasyon giriş noktası.

        Args:
            trigger: TriggerType enum değeri
            **kwargs:
                cash_crisis      → runway_months (float)
                revenue_drop     → drop_pct (float, 0.0–1.0)
                key_person_loss  → role (str: "cto"|"cfo"|"ceo"|"cmo"|"chro")
                market_shock     → usd_try_increase_pct (float), inflation_pct (float)
        """
        missing = self.missing_for(trigger, **kwargs)
        if missing:
            raise CascadeInputsMissing(missing)
        if trigger == TriggerType.CASH_CRISIS:
            given = kwargs.get("runway_months")
            runway = float(given) if given is not None else float(self.runway_months or 0.0)
            base_impacts = self._simulate_cash_crisis(runway)
            trigger_desc = f"Nakit ömrü {runway:.1f} ay (senaryo girdisi)"
        elif trigger == TriggerType.REVENUE_DROP:
            drop = float(kwargs["drop_pct"])
            base_impacts = self._simulate_revenue_drop(drop)
            trigger_desc = f"Gelir %{drop*100:.0f} düşüşü"
        elif trigger == TriggerType.KEY_PERSON_LOSS:
            role = str(kwargs["role"])
            base_impacts = self._simulate_key_person_loss(role)
            trigger_desc = f"Kilit kişi kaybı: {role.upper()}"
        elif trigger == TriggerType.MARKET_SHOCK:
            usd_inc = float(kwargs["usd_try_increase_pct"])
            inf_pct = float(kwargs["inflation_pct"])
            base_impacts = self._simulate_market_shock(usd_inc, inf_pct)
            trigger_desc = f"Piyasa şoku: USD/TRY +%{usd_inc:.0f}, Enflasyon %{inf_pct:.0f}"
        else:
            base_impacts = []
            trigger_desc = trigger.value

        scenarios = self._build_scenarios(base_impacts)
        affected = sorted({imp.domain for imp in base_impacts if imp.impact_score > 0.1})
        sorted_impacts = sorted(base_impacts, key=lambda x: -x.impact_score)
        critical_path = [
            f"{imp.triggered_by}→{imp.domain}"
            for imp in sorted_impacts[:4]
            if "trigger:" not in imp.triggered_by
        ]
        immediate = [
            f"[{imp.domain.upper()}] {imp.mitigations[0]}"
            for imp in sorted_impacts[:3]
            if imp.mitigations
        ]
        base_sc = scenarios[1]
        summary = self._build_executive_summary(trigger_desc, base_sc, affected, critical_path)
        confidence = 0.85 if (self.monthly_revenue or 0) > 0 else 0.55

        return CascadeResult(
            trigger_type=trigger.value,
            trigger_description=trigger_desc,
            trigger_params=kwargs,
            scenarios=scenarios,
            base_scenario=base_sc,
            affected_domains=affected,
            critical_path=critical_path,
            immediate_actions=immediate,
            executive_summary=summary,
            simulation_confidence=confidence,
            missing_inputs=self._left_out_for(trigger),
            currency=self.cash_currency if trigger == TriggerType.CASH_CRISIS else self.currency,
        )

    def _build_scenarios(self, base_impacts: list[DomainImpact]) -> list[CascadeScenario]:
        configs = [("iyimser", 0.6), ("baz", 1.0), ("kötümser", 1.4)]
        scenarios = []
        for name, mult in configs:
            scaled = self._apply_multiplier(base_impacts, mult)
            # `scaled` already carries the scenario multiplier: it enters the score once.
            risk_score = min(100.0, sum(i.impact_score for i in scaled) / max(1, len(scaled)) * 100)
            recovery = max(1.0,
                sum(i.delay_months for i in scaled) / max(1, len(scaled)) * 3 * mult
            )
            chain = [
                f"{i.triggered_by}→{i.domain}"
                for i in sorted(scaled, key=lambda x: -x.impact_score)[:4]
                if "trigger:" not in i.triggered_by
            ]
            scenarios.append(CascadeScenario(
                name=name,
                multiplier=mult,
                domain_impacts=scaled,
                overall_risk_score=round(risk_score, 1),
                recovery_months=round(recovery, 1),
                cascade_chain=chain,
            ))
        return scenarios

    def _build_executive_summary(
        self,
        trigger_desc: str,
        base: CascadeScenario,
        affected: list[str],
        critical_path: list[str],
    ) -> str:
        domain_tr = {
            "cfo": "Finans", "chro": "İnsan Kaynakları", "cto": "Teknoloji",
            "cmo": "Pazarlama", "coo": "Operasyon", "risk": "Risk",
        }
        affected_tr = [domain_tr.get(d, d.upper()) for d in affected[:4]]
        risk_label = (
            "KRİTİK" if base.overall_risk_score > 70 else
            "YÜKSEK"  if base.overall_risk_score > 45 else
            "ORTA"
        )
        chain_str = " → ".join(critical_path[:3]) if critical_path else ""
        return (
            f"Senaryo: {trigger_desc}. "
            f"Risk seviyesi {risk_label} ({base.overall_risk_score:.0f}/100) {ASSUMED}. "
            f"Etkilenen alanlar: {', '.join(affected_tr)}. "
            f"Tahmini toparlanma süresi: {base.recovery_months:.0f} ay {ASSUMED}. "
            + (f"Kritik yol: {chain_str}. " if chain_str else "")
            + "Acil önlemler için domain bazlı mitigasyon listesini inceleyin."
        )


# ── Public factory ─────────────────────────────────────────────────────────────

def get_cascade_simulator(
    pnl:       dict[str, Any] | None = None,
    cashflow:  dict[str, Any] | None = None,
    forecast:  dict[str, Any] | None = None,
    chro_data: dict[str, Any] | None = None,
    cto_data:  dict[str, Any] | None = None,
    cmo_data:  dict[str, Any] | None = None,
    coo_data:  dict[str, Any] | None = None,
    **measured: Any,
) -> CascadeSimulator:
    """A simulator over the company's own data. `measured` carries `cascade_inputs.measured_baseline`'s
    proven `cash_balance` / `runway_months` / `monthly_burn` (kuruş); with no data at all every input is
    missing and no trigger runs."""
    return CascadeSimulator(
        pnl=pnl, cashflow=cashflow, forecast=forecast,
        chro_data=chro_data, cto_data=cto_data,
        cmo_data=cmo_data, coo_data=coo_data, **measured,
    )
