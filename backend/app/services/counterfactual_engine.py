"""
Counterfactual Engine — S6: "Ne Olurdu?" Simülasyonu

Rakiplerin yapamadığı şey: şirketin gerçek verisiyle
"şu aksiyonu alsaydık ne olurdu?" sorusuna yanıt vermek.

Desteklenen senaryolar:
  - Personel artırımı / azaltımı
  - Maliyet kesintisi
  - Fiyat artışı
  - Yeni ürün/segment ekleme
  - Pazarlama yatırımı artışı
  - Kira optimizasyonu

Her simülasyon şunu döndürür:
  - Net gelir etkisi (TRY)
  - Break-even süre (ay)
  - Cashflow risk skoru
  - Tek (baz) sonuç; iyimser / kötümser taraf, kullanıcı kendi varsayımını girmedikçe boştur
  - Tavsiye metni (Türkçe)

Kullanım:
    engine = CounterfactualEngine(pnl, cashflow)

    result = engine.simulate_headcount_change(
        delta=2,          # 2 kişi ekle
        avg_salary=50000, # aylık brüt (TRY)
        productivity_gain=0.15,  # %15 verimlilik artışı
    )
    print(result.net_impact_try)
    print(result.breakeven_months)
    print(result.recommendation)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.core.currency_totals import DEFAULT_BASE, fmt_money, normalise
from app.services.runway_display import runway_for_display

logger = logging.getLogger(__name__)


# Pass as `target_category` to cut every operating expense line (the cost of goods sold is not one of them).
TOTAL_OPEX = "total_opex"

# An optimistic / pessimistic figure made by a fixed multiplier is nobody's estimate: the field stays, empty.
SIDE_NOT_COMPUTED = "Bu taraf için varsayım girilmedi. Kendi varsayımınızla yeniden hesaplayabilirsiniz."


def tl(lira: float) -> str:
    """An amount in lira as Turkish text writes it: ₺1.234,56."""
    return fmt_money(round(lira * 100), DEFAULT_BASE)


def period_opex(pnl: dict[str, Any]) -> float | None:
    """The period's operating expense: `total_opex`, or the sum of its lines (the stored report has no total)."""
    total = pnl.get("total_opex")
    if total is not None:
        return float(total)
    lines = pnl.get("opex") or {}
    if not lines or any(v is None for v in lines.values()):
        return None
    return float(sum(lines.values()))


@dataclass(frozen=True)
class MonthlyBasis:
    """How many months the report's totals cover, or what is missing to say an amount per month in lira."""

    months: int | None
    missing: tuple[str, ...]

    @property
    def divisor(self) -> int:
        return self.months or 1     # only reached by figures `missing` already withholds

    @property
    def note(self) -> str:
        return f"Aylık tutarlar {self.months} aylık kaydın ortalamasıdır (tahmini)"


def monthly_basis(pnl: dict[str, Any], cashflow: dict[str, Any]) -> MonthlyBasis:
    """The months in the report's own cash series; never an assumed twelve.

    Income and expense can rest on rows (invoices) outside those months. Then the series' count is not theirs, and no
    other count is known. A report in another currency has no lira figure at all.
    """
    from app.services.company_view import months_of

    covered = months_of({"cashflow": cashflow})
    missing: list[str] = []
    if not covered:
        missing.append("kayıtların kaç ayı kapsadığı (aylık nakit serisi)")
    else:
        first, last = (str(pnl.get(k) or "")[:7] for k in ("period_start", "period_end"))
        if (first and first < covered[0]) or (last and last > covered[-1]):
            missing.append(
                f"kayıtların kaç ayı kapsadığı (gelir ve gider {first} – {last}, nakit serisi {covered[0]} – {covered[-1]})"
            )
    currency = normalise(pnl.get("currency"))
    if currency and currency != DEFAULT_BASE:
        missing.append(f"lira tutarlar (bu hesap yalnız TL ile çalışır; kayıtlarınız {currency} cinsinden)")
    return MonthlyBasis(len(covered) or None, tuple(missing))


# ── Simülasyon sonucu ─────────────────────────────────────────────────────────

@dataclass
class SimulationScenario:
    name: str          # "iyimser" | "baz" | "kötümser"
    net_impact_try: float | None    # ufuk boyunca net etki (TRY); None = hesaplanmadı
    cashflow_impact_monthly: float | None  # aylık nakit etkisi
    breakeven_months: float | None  # None = hiç break-even olmaz
    not_computed_reason: str | None = None


def one_result(net: float, monthly_cash: float, breakeven: float | None) -> list[SimulationScenario]:
    """The computed result, between two sides that stay empty until the user gives an assumption for them."""
    return [
        SimulationScenario("iyimser", None, None, None, SIDE_NOT_COMPUTED),
        SimulationScenario("baz", net, monthly_cash, breakeven),
        SimulationScenario("kötümser", None, None, None, SIDE_NOT_COMPUTED),
    ]


@dataclass
class CounterfactualResult:
    action:            str                          # Alınan aksiyon
    description:       str                          # Detaylı açıklama
    scenarios:         list[SimulationScenario]     # yalnız "baz" hesaplanır (bkz. one_result)
    base_net_impact:   float                        # Baz senaryo 12ay net etki (TRY)
    breakeven_months:  float | None                 # Baz senaryo break-even
    cashflow_risk:     str                          # "low" | "medium" | "high" | "critical"
    recommendation:    str                          # Türkçe tavsiye
    assumptions:       list[str]                    # Varsayımlar
    sensitivity:       dict[str, float]             # Parametre değişimine duyarlılık

    def to_dict(self) -> dict[str, Any]:
        return {
            "action":           self.action,
            "description":      self.description,
            "scenarios": [
                {
                    "name":                     s.name,
                    "net_impact_try":           None if s.net_impact_try is None else round(s.net_impact_try),
                    "cashflow_impact_monthly":
                        None if s.cashflow_impact_monthly is None else round(s.cashflow_impact_monthly),
                    "breakeven_months":         round(s.breakeven_months, 1) if s.breakeven_months else None,
                    "not_computed_reason":      s.not_computed_reason,
                }
                for s in self.scenarios
            ],
            # Engine domain is lira; the wire contract for this key is
            # kuruş (decisionPacket.ts documents kuruş, the panel's fmtTL
            # divides, the ledger stores it beside kuruş figures).
            # `net_impact_try` keeps lira — its `_try` name says so.
            "base_net_impact":   round(self.base_net_impact * 100),
            "breakeven_months":  round(self.breakeven_months, 1) if self.breakeven_months else None,
            "cashflow_risk":     self.cashflow_risk,
            "recommendation":    self.recommendation,
            "assumptions":       self.assumptions,
            "sensitivity":       {k: round(v, 2) for k, v in self.sensitivity.items()},
        }


# ── Counterfactual Engine ─────────────────────────────────────────────────────

class CounterfactualInputsMissing(Exception):
    """A what-if cannot run: the company's data lacks inputs it needs (`missing` names them)."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__("hesaplanamıyor, eksik: " + ", ".join(missing))
        self.missing = missing


class CounterfactualEngine:
    """
    Şirket verisine dayalı "ne olurdu?" simülasyonu.

    Tüm hesaplamalar deterministik — LLM sadece tavsiye metnini yazar.
    """

    def __init__(
        self,
        pnl: dict[str, Any] | None = None,
        cashflow: dict[str, Any] | None = None,
        forecast: dict[str, Any] | None = None,
    ) -> None:
        self.pnl      = pnl or {}
        self.cashflow = cashflow or {}
        self.forecast = forecast or {}

        # Temel metrikler (kuruş → TRY dönüşümü). A figure the data does not carry is missing, not zero:
        # `_need` refuses to compute from it.
        self.absent: set[str] = set()

        def known(source: dict[str, Any], key: str, name: str) -> float:
            value = source.get(key)
            if value is None:
                self.absent.add(name)
                return 0.0
            return float(value)

        self.basis            = monthly_basis(self.pnl, self.cashflow)
        months                = self.basis.divisor
        self.monthly_revenue  = known(self.pnl, "revenue", "gelir") / 100 / months
        self.monthly_opex     = known({TOTAL_OPEX: period_opex(self.pnl)}, TOTAL_OPEX, "gider") / 100 / months
        self.net_margin       = float(self.pnl.get("net_margin") or 0)
        self.monthly_net_cash = known(self.cashflow, "net_change", "nakit akışı") / 100 / months

        # Nakit ömrü (runway)
        # The runway and its class come from the one reader (`runway_display`): critical needs a proven balance.
        self.runway_view = runway_for_display(self.forecast)
        self.runway_months = self.runway_view.months

    def _need(self, *names: str) -> None:
        """Refuse to compute from inputs the company's data does not carry (no month count: no monthly amount)."""
        missing = [n for n in names if n in self.absent] + list(self.basis.missing)
        if missing:
            raise CounterfactualInputsMissing(missing)

    # ── S6-2: Personel değişimi simülasyonu ──────────────────────────────────

    def simulate_headcount_change(
        self,
        delta: int,                        # pozitif = artış, negatif = azaltım
        avg_monthly_salary_try: float,     # brüt aylık maaş (kullanıcı girdisi)
        productivity_gain_pct: float,      # verimlilik/gelir artışı varsayımı (kullanıcı girdisi)
        onboarding_months: int = 2,        # tam verime ulaşma süresi
        horizon_months: int = 12,
    ) -> CounterfactualResult:
        """
        Personel artırımı veya azaltımı etkisini simüle et.

        Hesaplama:
          Maliyet = delta × maaş × (1 + SGK_işveren) × horizon
          Gelir artışı = mevcut_gelir × productivity_gain × ramp_up_faktörü
          Net etki = Gelir artışı - Maliyet artışı
        """
        self._need("gelir", "gider")
        SGK_RATE = 0.225  # işveren SGK payı
        monthly_cost = delta * avg_monthly_salary_try * (1 + SGK_RATE)
        total_cost_12m = monthly_cost * horizon_months

        # Ramp-up: onboarding döneminde tam verimde değil
        effective_months = max(0, horizon_months - onboarding_months)
        ramp_factor = effective_months / horizon_months if horizon_months > 0 else 0

        # Gelir etkisi (verimlilik)
        if delta > 0:
            revenue_gain_monthly = self.monthly_revenue * productivity_gain_pct * ramp_factor * abs(delta)
            total_revenue_gain = revenue_gain_monthly * horizon_months
        else:
            # Azaltımda: risk olarak velosity kaybı, tam kazanç değil
            revenue_gain_monthly = -(self.monthly_revenue * productivity_gain_pct * 0.5 * abs(delta))
            total_revenue_gain = revenue_gain_monthly * horizon_months

        # Baz senaryo net etki
        base_net = total_revenue_gain - total_cost_12m

        # Break-even
        if monthly_cost > 0 and revenue_gain_monthly > 0:
            be_months = monthly_cost / revenue_gain_monthly if revenue_gain_monthly > monthly_cost / horizon_months else None
            if be_months and be_months > 0:
                be_months = monthly_cost / max(revenue_gain_monthly - monthly_cost, 0.01)
        elif delta < 0:
            be_months = 0.0  # Azaltım = anlık tasarruf
        else:
            be_months = None  # Break-even yok (maliyet > gelir)

        monthly_effect = revenue_gain_monthly - monthly_cost
        scenarios = one_result(base_net, monthly_effect, be_months)

        # Cashflow risk
        new_monthly_cash = self.monthly_net_cash + monthly_effect
        if new_monthly_cash < 0 and self.runway_view.level == "critical":
            cf_risk = "critical"
        elif new_monthly_cash < 0:
            cf_risk = "high"
        elif abs(monthly_cost) > self.monthly_opex * 0.2:
            cf_risk = "medium"
        else:
            cf_risk = "low"

        # Türkçe tavsiye
        if delta > 0:
            if base_net > 0 and (be_months or 999) < 8:
                recommendation = (
                    f"{delta} kişilik işe alım önerilir. "
                    f"Baz senaryoda {horizon_months} ayda {tl(base_net)} net etki, "
                    f"tahmini break-even {be_months:.1f} ay. "
                    f"Cashflow riski: {cf_risk}."
                )
            else:
                recommendation = (
                    f"{delta} kişilik işe alım dikkatli değerlendirilmeli. "
                    f"Break-even {'belirsiz' if not be_months else f'{be_months:.1f} ay'} "
                    f"ve cashflow riski {cf_risk}. "
                    f"Önce freelance/contract deneyin."
                )
        else:
            recommendation = (
                f"{abs(delta)} kişilik kadro azaltımı aylık {tl(abs(monthly_cost))} tasarruf sağlar. "
                f"Ancak verimlilik kaybı ve moral etkisi göz önünde bulundurulmalı."
            )

        return CounterfactualResult(
            action=f"Personel {'Artırımı' if delta > 0 else 'Azaltımı'} ({delta:+d} kişi)",
            description=f"Aylık {abs(delta)} × {tl(avg_monthly_salary_try)} (brüt) maaş",
            scenarios=scenarios,
            base_net_impact=base_net,
            breakeven_months=be_months,
            cashflow_risk=cf_risk,
            recommendation=recommendation,
            assumptions=[
                f"Brüt maaş (girdi): {tl(avg_monthly_salary_try)}/ay",
                f"SGK işveren payı: %{SGK_RATE*100:.0f}",
                f"Verimlilik etkisi (varsayım): %{productivity_gain_pct*100:.0f}",
                f"Onboarding süresi: {onboarding_months} ay",
                f"Ramp-up faktörü: {ramp_factor:.2f}",
                self.basis.note,
            ],
            sensitivity={
                "salary_+10pct":       round((total_cost_12m * 1.1 - total_revenue_gain) * -1),
                "productivity_+5pct":  round(self.monthly_revenue * (productivity_gain_pct + 0.05) * ramp_factor * abs(delta) * horizon_months - total_cost_12m),
                "horizon_6m":          round(self.monthly_revenue * productivity_gain_pct * ramp_factor * abs(delta) * 6 - monthly_cost * 6),
            },
        )

    # ── S6-3: Maliyet kesintisi simülasyonu ───────────────────────────────────

    def simulate_cost_reduction(
        self,
        target_category: str,
        reduction_pct: float,              # kesinti yüzdesi (0.0-1.0)
        one_time_cost_try: float = 0.0,    # geçiş maliyeti (varsa)
        horizon_months: int = 12,
    ) -> CounterfactualResult:
        """
        Belirli bir gider kaleminde maliyet kesintisi simülasyonu.

        Örnek: Kira maliyetini %30 düşürme (ofis küçültme)
        """
        if target_category == TOTAL_OPEX:
            period_cost = period_opex(self.pnl)
        else:
            period_cost = (self.pnl.get("opex") or {}).get(target_category)
        missing = []
        if not period_cost:
            # No such line in the P&L: no share of total opex is guessed in its place.
            missing.append("gider kalemleri (P&L)" if target_category == TOTAL_OPEX
                           else f"'{category_label(target_category)}' gider kalemi")
        missing += self.basis.missing
        if missing or not period_cost:
            raise CounterfactualInputsMissing(missing)

        months = self.basis.divisor
        category_cost_monthly = period_cost / 100 / months
        monthly_saving = category_cost_monthly * reduction_pct
        # Divided last, so a round amount stays exact to the kuruş.
        total_saving_12m = period_cost * reduction_pct * horizon_months / months / 100 - one_time_cost_try

        # Break-even (eğer geçiş maliyeti varsa)
        be_months = one_time_cost_try / monthly_saving if monthly_saving > 0 and one_time_cost_try > 0 else 0.0

        scenarios = one_result(total_saving_12m, monthly_saving, be_months)

        # Cashflow risk — tasarruf işlemleri genelde düşük riskli
        cf_risk = "low" if monthly_saving > 0 else "medium"

        category_tr = {
            "rent": "kira", "salary": "personel", "marketing": "pazarlama",
            "technology": "teknoloji", "utilities": "faturalar",
        }.get(target_category) or category_label(target_category).lower()

        subject = "Toplam faaliyet giderinde" if target_category == TOTAL_OPEX else f"{category_tr.title()} giderlerinde"
        recommendation = (
            f"{subject} %{reduction_pct*100:g} kesinti "
            f"aylık {tl(monthly_saving)} tasarruf sağlar. "
            f"{horizon_months} aylık net etki (tahmini): {tl(total_saving_12m)}. "
            + (f"Geçiş maliyeti {be_months:.1f} ayda geri dönüşü sağlanır." if one_time_cost_try > 0 else "Anlık tasarruf başlar.")
        )

        return CounterfactualResult(
            action=f"{category_label(target_category)} Maliyet Kesintisi (%{reduction_pct*100:g})",
            description=f"Aylık {tl(category_cost_monthly)} → {tl(category_cost_monthly*(1-reduction_pct))}",
            scenarios=scenarios,
            base_net_impact=total_saving_12m,
            breakeven_months=be_months if be_months > 0 else None,
            cashflow_risk=cf_risk,
            recommendation=recommendation,
            assumptions=[
                f"Mevcut {category_label(target_category).lower()} maliyeti: aylık {tl(category_cost_monthly)}",
                f"Kesinti oranı: %{reduction_pct*100:g}",
                f"Geçiş maliyeti: {tl(one_time_cost_try)}",
                "Kesintinin diğer giderlere yansıması modellenmedi",
                *(["Satılan malın maliyeti bu toplama dahil değil"] if target_category == TOTAL_OPEX else []),
                self.basis.note,
            ],
            sensitivity={
                "reduction_-5pct":     round(monthly_saving * 0.95 * horizon_months - one_time_cost_try),
                "one_time_cost_+20pct": round(total_saving_12m - one_time_cost_try * 0.2),
                "horizon_6m":          round(monthly_saving * 6 - one_time_cost_try),
            },
        )

    def simulate_price_increase(
        self,
        increase_pct: float,               # fiyat artışı (0.0-1.0)
        churn_rate_increase: float,        # beklenen müşteri kaybı (kullanıcı varsayımı)
        horizon_months: int = 12,
    ) -> CounterfactualResult:
        """Fiyat artışı simülasyonu — gelir artışı vs. müşteri kaybı dengesi."""
        self._need("gelir")
        current_monthly_revenue = self.monthly_revenue

        # Net gelir etkisi = (1 + fiyat_artışı) × (1 - churn) - 1
        net_revenue_factor = (1 + increase_pct) * (1 - churn_rate_increase) - 1
        monthly_net_gain = current_monthly_revenue * net_revenue_factor
        total_net_gain = monthly_net_gain * horizon_months

        be_months = None  # Fiyat artışı anlık etki

        scenarios = one_result(total_net_gain, monthly_net_gain, None)

        if monthly_net_gain > 0:
            recommendation = (
                f"%{increase_pct*100:g} fiyat artışı tavsiye edilir. "
                f"Beklenen {churn_rate_increase*100:g}% müşteri kaybına rağmen "
                f"aylık {tl(monthly_net_gain)} net kazanç sağlanır."
            )
        else:
            recommendation = (
                f"%{increase_pct*100:g} fiyat artışı riskli. "
                f"Müşteri kaybı gelir artışını aşıyor. "
                f"Daha küçük bir artış (%{increase_pct*50:.0f}) veya değer paketi artırımı önerin."
            )

        return CounterfactualResult(
            action=f"Fiyat Artışı (%{increase_pct*100:g})",
            description=f"Net gelir faktörü: {net_revenue_factor:+.1%}",
            scenarios=scenarios,
            base_net_impact=total_net_gain,
            breakeven_months=be_months,
            cashflow_risk="low" if monthly_net_gain > 0 else "medium",
            recommendation=recommendation,
            assumptions=[
                f"Fiyat artışı: %{increase_pct*100:g}",
                f"Beklenen churn artışı (varsayım): %{churn_rate_increase*100:g}",
                "Mevcut müşteri tabanı korunuyor varsayıldı",
                "Rekabet tepkisi modellenmedi",
                self.basis.note,
            ],
            sensitivity={
                "churn_+5pct":     round((1 + increase_pct) * (1 - churn_rate_increase - 0.05) - 1) * int(current_monthly_revenue * horizon_months),
                "increase_-5pct":  round((1 + increase_pct - 0.05) * (1 - churn_rate_increase) - 1) * int(current_monthly_revenue * horizon_months),
            },
        )


# ── API giriş noktası ──────────────────────────────────────────────────────────

def get_counterfactual_engine(
    pnl: dict[str, Any] | None = None,
    cashflow: dict[str, Any] | None = None,
    forecast: dict[str, Any] | None = None,
) -> CounterfactualEngine:
    return CounterfactualEngine(pnl=pnl, cashflow=cashflow, forecast=forecast)


# The report's category keys in the words a business owner uses: a raw key ("other_expense") is never shown.
CATEGORY_TR = {
    "salary": "Maaş", "rent": "Kira", "utilities": "Yardımcı giderler", "marketing": "Pazarlama",
    "technology": "Teknoloji", "other_expense": "Diğer gider", "cogs": "Satılan malın maliyeti",
    TOTAL_OPEX: "Toplam faaliyet gideri",
}


def category_label(key: str) -> str:
    return CATEGORY_TR.get(key) or key.replace("_", " ").capitalize()


@dataclass
class PresetOutcome:
    """One preset: its result, or why the data cannot answer it. Never a result built on a stand-in."""

    label: str
    result: CounterfactualResult | None
    unavailable_reason: str | None = None
    from_books: bool = False     # computed from the report alone: its records can still be too short for it


def compute_presets(
    pnl: dict[str, Any],
    cashflow: dict[str, Any],
    forecast: dict[str, Any],
) -> list[PresetOutcome]:
    """The "ne olurdu?" presets the product puts in front of a manager, each computed or marked unavailable.

    Shared by the simulate endpoints and the decision packet: one definition of *which* options we offer.
    A preset needs the company's own figures, and an assumption (a salary, a churn rate) is only ever the
    user's input: none is filled in here. So:

    - hiring needs the people's salary and a productivity assumption; the product holds neither: unavailable;
    - the cost cut runs on the largest real opex line, the cut being the scenario named in its label;
    - the price increase needs a churn assumption: unavailable.
    """
    engine = CounterfactualEngine(pnl=pnl, cashflow=cashflow, forecast=forecast)
    opex = pnl.get("opex") or {}
    outcomes: list[PresetOutcome] = [
        PresetOutcome(
            "2 Kişi İşe Alma", None,
            "Çalışan sayısı, ortalama maaş ve verimlilik varsayımı gerekir; bu veri sistemde yok. "
            "Maaşı ve varsayımı kendiniz girerek simülasyon çalıştırabilirsiniz.",
        ),
    ]
    if opex:
        top_cat = max(opex, key=lambda k: opex[k] or 0)
        label = f"{category_label(top_cat)} %20 kesinti"
        try:
            outcomes.append(PresetOutcome(
                label, engine.simulate_cost_reduction(target_category=top_cat, reduction_pct=0.20),
                from_books=True,
            ))
        except CounterfactualInputsMissing as exc:
            outcomes.append(PresetOutcome(label, None, str(exc), from_books=True))
    else:
        outcomes.append(PresetOutcome("Gider Kesintisi", None, "Gider kalemleri (P&L) bulunamadı."))
    outcomes.append(PresetOutcome(
        "%10 Fiyat Artışı", None,
        "Beklenen müşteri kaybı bir varsayımdır ve sizden gelmelidir; girerek simülasyon çalıştırabilirsiniz.",
    ))
    return outcomes


def compute_preset_results(
    pnl: dict[str, Any],
    cashflow: dict[str, Any],
    forecast: dict[str, Any],
) -> list[tuple[str, CounterfactualResult]]:
    """Only the presets the data can answer (see `compute_presets` for the others and their reasons)."""
    return [(o.label, o.result) for o in compute_presets(pnl, cashflow, forecast) if o.result is not None]
