"""
LLM Structured Output Service
==============================

Merkezi Pydantic schema'lar ve LangChain `.with_structured_output()` wrapper'ı.

Neden structured output?
  - LLM bazen JSON döner, bazen markdown, bazen düz metin → tutarsız
  - Pydantic validation → yanlış format anında hata verir
  - Frontend her zaman tutarlı alan adları alır
  - LLM key yoksa template-based fallback devreye girer

Kullanım:
    from app.services.llm_structured import get_pnl_narrative, PnLNarrative

    narrative = await get_pnl_narrative(pnl_data, settings)
    # narrative.summary, narrative.risks, narrative.actions guaranteed

Desteklenen agent'lar:
  - PnL (P&L commentary)
  - CashFlow (nakit akışı yorumu)
  - Forecast (tahmin yorumu)
  - Budget (bütçe sapma yorumu)
  - Tax (vergi takvimi özeti)
  - Anomaly (anormal işlem özeti)
"""
from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

from app.core import degraded
from app.core.currency_totals import fmt_amount
from app.core.llm_key import is_placeholder_key as _is_placeholder_key  # one shared predicate
from app.core.narrative_text import plain_turkish, severity_label
from app.services.runway import watch_phrase
from app.services.runway_claims import enforce_model
from app.services.runway_display import runway_for_display

logger = logging.getLogger(__name__)

# ── Structured Output Schemas ─────────────────────────────────────────────────


class ActionItem(BaseModel):
    """Single actionable item for executive."""
    action: str = Field(description="Yapılması gereken eylem (fiil ile başlar)")
    urgency: str = Field(
        default="normal",
        description="Aciliyet: 'immediate' | 'this_week' | 'this_month' | 'normal'"
    )
    impact: str = Field(
        default="medium",
        description="Etki: 'high' | 'medium' | 'low'"
    )


class RiskItem(BaseModel):
    """Single identified risk."""
    risk: str = Field(description="Risk açıklaması (1-2 cümle)")
    severity: str = Field(
        default="medium",
        description="Seviye: 'critical' | 'high' | 'medium' | 'low'"
    )


class PnLNarrative(BaseModel):
    """Structured P&L narrative from CFO perspective."""
    summary: str = Field(
        description="Finansal durumun genel değerlendirmesi (2-3 cümle)"
    )
    highlights: list[str] = Field(
        default_factory=list,
        description="Öne çıkan olumlu noktalar (en fazla 3)",
        max_length=3,
    )
    risks: list[RiskItem] = Field(
        default_factory=list,
        description="Tespit edilen riskler (en fazla 3)",
        max_length=3,
    )
    actions: list[ActionItem] = Field(
        default_factory=list,
        description="Yöneticinin yapması gereken somut adımlar (2-4 eylem)",
        min_length=1,
        max_length=4,
    )
    benchmark_note: str | None = Field(
        default=None,
        description="Sektör karşılaştırması notu (varsa)"
    )

    def to_text(self) -> str:
        """Convert structured narrative to plain text for backward compatibility."""
        parts = [self.summary]
        if self.risks:
            parts.append("\nRiskler:")
            for r in self.risks:
                parts.append(f"• {severity_label(r.severity)}: {r.risk}")
        if self.actions:
            parts.append("\nÖnerilen eylemler:")
            for i, a in enumerate(self.actions, 1):
                parts.append(f"{i}. {a.action}")
        if self.benchmark_note:
            parts.append(f"\n{self.benchmark_note}")
        return plain_turkish("\n".join(parts))


class CashFlowNarrative(BaseModel):
    """Structured Cash Flow narrative."""
    summary: str = Field(
        description="Nakit akışının 2-3 cümlelik özeti"
    )
    liquidity_assessment: str = Field(
        description="Likidite durumu değerlendirmesi (güvenli/dikkatli/riskli)"
    )
    risks: list[RiskItem] = Field(
        default_factory=list,
        description="Nakit riski uyarıları (en fazla 3)",
        max_length=3,
    )
    actions: list[ActionItem] = Field(
        default_factory=list,
        description="Nakit yönetimi önerileri (1-3 eylem)",
        max_length=3,
    )
    runway_comment: str | None = Field(
        default=None,
        description="Nakit pisti yorumu (varsa)"
    )

    def to_text(self) -> str:
        parts = [self.summary, self.liquidity_assessment]
        if self.runway_comment:
            parts.append(self.runway_comment)
        if self.risks:
            parts.append("\nLikidite riskleri:")
            for r in self.risks:
                parts.append(f"• {r.risk}")
        if self.actions:
            parts.append("\nÖneriler:")
            for act in self.actions:
                parts.append(f"• {act.action}")
        return plain_turkish("\n".join(parts))


class ForecastNarrative(BaseModel):
    """Structured Forecast narrative."""
    summary: str = Field(
        description="12 aylık tahmin özeti (2-3 cümle)"
    )
    base_scenario_comment: str = Field(
        description="Baz senaryonun yorumu"
    )
    key_assumptions: list[str] = Field(
        default_factory=list,
        description="Kritik varsayımlar (en fazla 3)",
        max_length=3,
    )
    risks: list[RiskItem] = Field(
        default_factory=list,
        description="Tahmin riskleri",
        max_length=3,
    )
    actions: list[ActionItem] = Field(
        default_factory=list,
        description="Gelecek dönem için öneriler",
        max_length=3,
    )

    def to_text(self) -> str:
        parts = [self.summary, self.base_scenario_comment]
        if self.key_assumptions:
            parts.append("\nTemel varsayımlar:")
            for a in self.key_assumptions:
                parts.append(f"• {a}")
        if self.risks:
            parts.append("\nTahmin riskleri:")
            for r in self.risks:
                parts.append(f"• {r.risk}")
        if self.actions:
            parts.append("\nÖneriler:")
            for act in self.actions:
                parts.append(f"• {act.action}")
        return plain_turkish("\n".join(parts))


# ── Template-based fallback (no LLM key needed) ───────────────────────────────

def _pnl_narrative_template(pnl: dict[str, Any]) -> PnLNarrative:
    """
    Deterministic narrative based on P&L data.
    Used when LLM key is not configured.
    The thresholds are the product's own warning levels. No sector figure reaches this function, so nothing here is
    compared with a sector or an average (`api/benchmark` does that, from its own data).
    """
    cur = pnl.get("currency")  # the currency the figures are in; bare when none is stated
    revenue = pnl.get("revenue", 0) / 100
    gross_margin = pnl.get("gross_margin", 0)
    net_margin = pnl.get("net_margin", 0)
    ebitda_margin = pnl.get("ebitda_margin", 0)
    net_income = pnl.get("net_income", 0) / 100

    # Summary
    if net_income > 0 and net_margin > 0.10:
        summary = (
            f"Gelir tablosu güçlü görünüm sergilemektedir. "
            f"{fmt_amount(revenue, cur)} gelir üzerinden %{net_margin*100:.1f} net marj elde edilmiştir. "
            f"EBITDA marjı %{ebitda_margin*100:.1f} olarak hesaplanmıştır."
        )
    elif net_income > 0:
        summary = (
            f"{fmt_amount(revenue, cur)} gelirle kârlı bir dönem geçirilmiştir. "
            f"Net marj %{net_margin*100:.1f} ile kabul edilebilir aralıktadır. "
            f"Brüt kâr marjının %{gross_margin*100:.1f} ile iyileştirme potansiyeli taşıdığı değerlendirilmektedir."
        )
    else:
        summary = (
            f"{fmt_amount(revenue, cur)} gelire karşın zarar edilmiştir (net marj: %{net_margin*100:.1f}). "
            f"Gider yapısının acil olarak gözden geçirilmesi önerilmektedir."
        )

    # Risks
    risks = []
    if gross_margin < 0.20:
        risks.append(RiskItem(
            risk=f"Brüt marj %{gross_margin*100:.1f} ile kritik düzeyde düşük — satış fiyatlaması veya tedarik maliyetleri gözden geçirilmeli.",
            severity="critical"
        ))
    elif gross_margin < 0.35:
        risks.append(RiskItem(
            risk=f"Brüt marj %{gross_margin*100:.1f} ile uyarı eşiği olan %35'in altında — rekabetçi fiyatlandırma baskısı olabilir.",
            severity="high"
        ))

    if net_margin < 0:
        risks.append(RiskItem(
            risk=f"İşletme zararla kapanmaktadır (%{net_margin*100:.1f}) — acil maliyet optimizasyonu gereklidir.",
            severity="critical"
        ))
    elif net_margin < 0.05:
        risks.append(RiskItem(
            risk=f"Net marj %{net_margin*100:.1f} ile çok düşük — herhangi bir negatif şok zarara neden olabilir.",
            severity="high"
        ))

    opex = pnl.get("opex", {})
    salary_ratio = (opex.get("salary", 0) / pnl["revenue"]) if pnl.get("revenue") else 0
    if salary_ratio > 0.50:
        risks.append(RiskItem(
            risk=f"Personel giderleri gelirin %{salary_ratio*100:.0f}'ini oluşturuyor — verimlilik artışı veya otomasyonu değerlendirin.",
            severity="medium"
        ))

    # Actions
    actions = []
    if net_margin < 0.05:
        actions.append(ActionItem(
            action="Operasyonel giderlerin kategori bazında detaylı analizini yapın ve en büyük 3 kalem için tasarruf hedefi belirleyin.",
            urgency="immediate",
            impact="high"
        ))
    if gross_margin < 0.30:
        actions.append(ActionItem(
            action="Tedarikçi fiyatlarını yeniden müzakere edin veya yüksek maliyetli ürün/hizmetlerin fiyatını gözden geçirin.",
            urgency="this_week",
            impact="high"
        ))
    actions.append(ActionItem(
        action="Aylık P&L takibini otomatikleştirin ve kritik marj eşiklerine uyarı kuralları tanımlayın.",
        urgency="this_month",
        impact="medium"
    ))

    return PnLNarrative(
        summary=summary,
        highlights=[
            f"Toplam gelir: {fmt_amount(revenue, cur)}",
            f"Brüt kâr marjı: %{gross_margin*100:.1f}",
        ] if net_income > 0 else [],
        risks=risks[:3],
        actions=actions[:4],
    )


def _cashflow_narrative_template(cashflow: dict[str, Any]) -> CashFlowNarrative:
    """Deterministic cash flow narrative."""
    cur = cashflow.get("currency")  # the currency the figures are in; bare when none is stated
    operating = cashflow.get("operating", 0) / 100
    net_change = cashflow.get("net_change", 0) / 100
    alerts = cashflow.get("alerts", [])

    if operating > 0 and net_change > 0:
        liquidity = "güvenli"
        summary = (
            f"Nakit akışı sağlıklı görünümdedir. "
            f"Faaliyet nakit akışı {fmt_amount(operating, cur)} ile pozitiftir. "
            f"Net nakit değişimi {fmt_amount(net_change, cur)} olarak gerçekleşmiştir."
        )
    elif operating > 0:
        liquidity = "dikkatli"
        summary = (
            f"Faaliyet nakit akışı pozitif ({fmt_amount(operating, cur)}) olmasına rağmen, "
            f"genel net nakit değişimi {fmt_amount(net_change, cur)} ile negatiftir. "
            f"Yatırım veya finansman faaliyetleri incelenmelidir."
        )
    else:
        liquidity = "riskli"
        summary = (
            f"Faaliyet nakit akışı {fmt_amount(operating, cur)} ile negatiftir. "
            f"İşletme kendi operasyonlarını finanse edememektedir. "
            f"Acil nakit yönetimi müdahalesi gereklidir."
        )

    risks = [
        RiskItem(risk=a.get("message", ""), severity=a.get("level", "medium"))
        for a in alerts[:3]
        if a.get("message")
    ]

    actions = []
    if operating < 0:
        actions.append(ActionItem(
            action="Gecikmiş alacakların tahsili için acil aksiyon planı oluşturun.",
            urgency="immediate",
            impact="high"
        ))
    actions.append(ActionItem(
        action="Haftalık nakit akış tahmini yaparak 4 haftalık likidite pozisyonunu izleyin.",
        urgency="this_week",
        impact="medium"
    ))

    return CashFlowNarrative(
        summary=summary,
        liquidity_assessment=f"Likidite durumu: {liquidity.upper()}",
        risks=risks,
        actions=actions[:3],
    )


def _forecast_narrative_template(forecast: dict[str, Any]) -> ForecastNarrative:
    """Deterministic forecast narrative."""
    scenarios = forecast.get("scenarios", {})
    base = scenarios.get("base", {})

    cur = forecast.get("currency")  # the forecast states none today: bare, never assumed
    if base.get("computed") is False:  # no projection was made: say so, no figure and no risk sentence from nothing
        return ForecastNarrative(
            summary=base.get("not_computed_reason") or "12 aylık tahmin hesaplanmadı: yeterli veri yok.",
            base_scenario_comment="Bu nedenle bir nakit akışı rakamı verilmiyor.",
        )
    base_net = base.get("twelve_month_net", 0) / 100
    base_view = runway_for_display(forecast)
    pess_view = runway_for_display(forecast, "pessimistic")
    pess_runway = pess_view.months

    if base_net > 0:
        summary = (
            f"Baz senaryoda 12 aylık net nakit akışı {fmt_amount(base_net, cur)} olarak öngörülmektedir. "
            "Bu, gelir ve giderin her ay sabit bir oranda (%1) arttığı varsayımına dayanır."
        )
        base_comment = "Baz senaryo mevcut operasyonel parametrelerin korunmasını varsayar."
    elif base_net == 0:
        summary = "Baz senaryoda 12 aylık net nakit akışı sıfır (gelir ve giderler birbirini karşılıyor)."
        base_comment = "Baz senaryo mevcut operasyonel parametrelerin korunmasını varsayar."
    else:
        summary = (
            f"Baz senaryoda 12 aylık net nakit akışı {fmt_amount(base_net, cur)} ile negatif öngörülmektedir. "
            f"Mevcut gider yapısında köklü değişiklikler yapılmazsa zorluklar beklenmektedir."
        )
        base_comment = "Baz senaryoda yapısal iyileştirmeler yapılmazsa sürdürülebilirlik riski mevcuttur."

    risks = []
    if pess_view.severity:  # a scenario is an assumption: its class is capped below critical (`runway_display`)
        risks.append(RiskItem(
            risk=f"Kötümser senaryoda nakit pisti {pess_runway} ay — acil finansman veya maliyet azaltımı planı hazırlayın.",
            severity=pess_view.severity
        ))
    if base_view.level:  # the measured runway carries its own class (critical only when proven), words and basis
        risks.append(RiskItem(
            risk=f"{base_view.label}: Nakit pisti: {base_view.text()} — acil finansman veya maliyet azaltımı planı hazırlayın.",
            severity=base_view.severity or "high",
        ))
    elif base_view.watch:  # the low-key band: neutral wording, never an alert class
        risks.append(RiskItem(
            risk=f"{watch_phrase(base_view.months or 0.0)} — büyüme yatırımları için dış finansman araştırın.",
            severity="medium",
        ))

    actions = [
        ActionItem(
            action="Aylık gerçekleşmeleri tahminle karşılaştırarak sapma analizi yapın.",
            urgency="this_month",
            impact="medium"
        ),
        ActionItem(
            action="Kötümser senaryo için acil eylem planı hazırlayın (hangi giderler kesilecek, hangi gelirler öne alınacak).",
            urgency="this_week",
            impact="high"
        ),
    ]

    return ForecastNarrative(
        summary=summary,
        base_scenario_comment=base_comment,
        key_assumptions=[
            "Mevcut müşteri tabanının korunması",
            "Kur ve enflasyon şoklarının tahmin aralığında kalması",
            "Tedarikçi fiyatlarının öngörülen seviyelerde seyretmesi",
        ],
        risks=risks[:3],
        actions=actions,
    )


# ── LLM-powered structured output ─────────────────────────────────────────────

def _template_or_raise(site: str, exc: BaseException) -> None:
    """The AI step failed: return (the caller shows its deterministic text) only for a failure that belongs to the
    model path. A refusal / disabled / budget stop is a normal state (logged at INFO); any other provider failure
    is counted and logged at ERROR; a programming error is re-raised."""
    from app.platform.llm_egress.policy import PolicyOff
    from app.platform.model_gateway import LLMBudgetExceeded, LLMUnavailable

    if isinstance(exc, LLMUnavailable | LLMBudgetExceeded | PolicyOff):
        logger.info("%s: AI step not run (%s), deterministic text used", site, type(exc).__name__)
        return
    degraded.soft_fail(site, exc)


def _budget_note(exc: BaseException, template: Any) -> Any:
    """The token budget stopped the AI step: the template says so on its first line (a no-key template stays as it was)."""
    from app.platform.model_gateway import LLMBudgetExceeded

    if isinstance(exc, LLMBudgetExceeded):
        template.summary = f"{exc.note}\n{template.summary}"
    return template


async def _structured(
    *,
    task: str,
    schema: type[BaseModel],
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
) -> Any:
    """
    Run a structured-output completion through the single LLM egress point
    (``app.platform.model_gateway``). Returns the validated pydantic instance.
    """
    from app.platform.model_gateway import complete

    result = await complete(
        task=task,
        prompt=user_prompt,
        system_prompt=system_prompt,
        schema=schema,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return result.parsed


async def call_llm(
    prompt: str,
    *,
    system_prompt: str | None = None,
    max_tokens: int = 512,
    task: str = "short_narrative",
) -> str:
    """
    Plain-text completion through the single LLM egress point.

    Returns "" when the model is unavailable (placeholder key) or errors, so
    callers can fall back to a deterministic string without try/except noise.
    """
    try:
        from app.platform.model_gateway import LLMUnavailable, complete

        try:
            result = await complete(
                task=task,
                prompt=prompt,
                system_prompt=system_prompt,
                max_tokens=max_tokens,
            )
            return result.text or ""
        except LLMUnavailable:
            return ""
    except Exception as exc:
        _template_or_raise("llm.call_llm", exc)
        return ""


def _router_model_for(task: str) -> str:
    """
    Resolve the best model ID for a given task type via LLMTaskRouter.
    Falls back to settings.llm_model if router is unavailable.
    """
    try:
        from app.services.llm_router import get_llm_router
        cfg = get_llm_router().select_model(task)
        return cfg.model_id
    except Exception:
        from app.config import get_settings

        return get_settings().llm_model


async def get_pnl_narrative(
    pnl: dict[str, Any],
    settings: Any,
) -> PnLNarrative:
    """
    Generate structured P&L narrative.
    Falls back to template if LLM key is not configured.
    Uses LLMTaskRouter → SHORT_NARRATIVE model for cost efficiency.
    """
    if _is_placeholder_key(settings.openai_api_key):
        logger.debug("LLM key not configured — using template-based P&L narrative")
        return _pnl_narrative_template(pnl)

    try:
        cur = pnl.get("currency")  # the currency the figures are in; bare when none is stated
        revenue = pnl.get("revenue", 0) / 100
        gross_margin = pnl.get("gross_margin", 0)
        net_margin = pnl.get("net_margin", 0)
        ebitda_margin = pnl.get("ebitda_margin", 0)
        net_income = pnl.get("net_income", 0) / 100

        summary_text = (
            f"Gelir: {fmt_amount(revenue, cur)}\n"
            f"Brüt Marj: %{gross_margin*100:.1f}\n"
            f"EBITDA Marjı: %{ebitda_margin*100:.1f}\n"
            f"Net Kâr: {fmt_amount(net_income, cur)} (%{net_margin*100:.1f})\n"
        )

        opex = pnl.get("opex", {})
        if opex:
            opex_lines = "\n".join(
                f"  - {k.replace('_', ' ').title()}: {fmt_amount(v/100, cur)}"
                for k, v in opex.items()
                if v and v > 0
            )
            summary_text += f"\nGider Kalemleri:\n{opex_lines}"

        narrative = await _structured(
            task="short_narrative",
            schema=PnLNarrative,
            system_prompt=(
                "Sen deneyimli bir Türk KOBİ CFO'sunun yapay zeka asistanısın. "
                "Verilen gelir tablosu verilerini analiz et ve Türkçe yapılandırılmış bir yönetici özeti oluştur. "
                "Tüm metin alanlarını Türkçe yaz. "
                "Düz metin yaz: markdown, yıldız, köşeli parantezli etiket kullanma. Sayıları Türkçe biçimle yaz (62.500; %60,5). "
                "Somut, sayısal, eyleme dönüştürülebilir öneriler ver. "
                "Sektörle ya da ortalamayla karşılaştırma yapma: sana böyle bir veri verilmedi."
            ),
            user_prompt=f"Gelir Tablosu:\n{summary_text}",
            temperature=0.1,
            max_tokens=1024,
        )
        narrative = narrative.model_copy(update={"benchmark_note": None})  # no sector figure was given to the model
        return enforce_model(narrative, [])  # no runway was given to the model: any it states is its own

    except Exception as exc:
        # The template is the product's no-AI mode, not a stand-in for a bug: a wrong keyword argument used to
        # turn every "AI" narrative into this template with one WARNING nobody read (ReasoningLoop, same shape).
        _template_or_raise("llm.pnl_narrative", exc)
        return _budget_note(exc, _pnl_narrative_template(pnl))


async def get_cashflow_narrative(
    cashflow: dict[str, Any],
    settings: Any,
) -> CashFlowNarrative:
    """Generate structured Cash Flow narrative.
    Uses LLMTaskRouter → METRIC_COMMENTARY for cost efficiency.
    """
    if _is_placeholder_key(settings.openai_api_key):
        return _cashflow_narrative_template(cashflow)

    try:
        cur = cashflow.get("currency")
        operating = cashflow.get("operating", 0) / 100
        investing = cashflow.get("investing", 0) / 100
        financing = cashflow.get("financing", 0) / 100
        net_change = cashflow.get("net_change", 0) / 100
        alerts = cashflow.get("alerts", [])

        summary_text = (
            f"Faaliyet Nakit Akışı: {fmt_amount(operating, cur)}\n"
            f"Yatırım Nakit Akışı: {fmt_amount(investing, cur)}\n"
            f"Finansman Nakit Akışı: {fmt_amount(financing, cur)}\n"
            f"Net Nakit Değişimi: {fmt_amount(net_change, cur)}\n"
        )
        if alerts:
            alert_text = "\n".join(f"  - {a.get('message', '')}" for a in alerts[:3])
            summary_text += f"\nMevcut Uyarılar:\n{alert_text}"

        narrative = await _structured(
            task="metric_commentary",
            schema=CashFlowNarrative,
            system_prompt=(
                "Sen bir CFO asistanısın. Nakit akışı verilerini analiz et ve "
                "Türkçe yapılandırılmış likidite değerlendirmesi oluştur. "
                "Düz metin yaz: markdown, yıldız, köşeli parantezli etiket kullanma. Sayıları Türkçe biçimle yaz (62.500; %60,5). "
            ),
            user_prompt=f"Nakit Akışı:\n{summary_text}",
            temperature=0.1,
            max_tokens=800,
        )
        # No runway was given to the model here: any it states is its own and is removed.
        return enforce_model(narrative, [])

    except Exception as exc:
        # The template is the product's no-AI mode, not a stand-in for a bug: a wrong keyword argument used to
        # turn every "AI" narrative into this template with one WARNING nobody read (ReasoningLoop, same shape).
        _template_or_raise("llm.cashflow_narrative", exc)
        return _budget_note(exc, _cashflow_narrative_template(cashflow))


async def get_forecast_narrative(
    forecast: dict[str, Any],
    settings: Any,
) -> ForecastNarrative:
    """Generate structured Forecast narrative.
    Uses LLMTaskRouter → MULTI_PERIOD (GPT-4o) for deeper reasoning.
    """
    if _is_placeholder_key(settings.openai_api_key):
        return _forecast_narrative_template(forecast)

    try:
        if (forecast.get("scenarios") or {}).get("base", {}).get("computed") is False:
            return _forecast_narrative_template(forecast)  # nothing was projected: nothing for a model to comment on
        cur = forecast.get("currency")
        scenarios = forecast.get("scenarios", {})
        lines = []
        for name, s in scenarios.items():
            net = s.get("twelve_month_net", 0) / 100
            runway = runway_for_display(forecast, name)
            lines.append(
                f"  {name}: 12 aylık net {fmt_amount(net, cur)}"
                + (f", nakit pisti {runway.text()}" if runway.months is not None else "")
            )

        narrative = await _structured(
            task="multi_period",
            schema=ForecastNarrative,
            system_prompt=(
                "Sen bir CFO asistanısın. 12 aylık finansal tahmin verilerini analiz et ve "
                "Türkçe yapılandırılmış tahmin yorumu oluştur. "
                "Düz metin yaz: markdown, yıldız, köşeli parantezli etiket kullanma. Sayıları Türkçe biçimle yaz (62.500; %60,5). "
            ),
            user_prompt="Tahmin Senaryoları:\n" + "\n".join(lines),
            temperature=0.1,
            max_tokens=800,
        )
        # The prompt carried each scenario's runway with its basis; the text may state those and no other.
        views = [runway_for_display(forecast, name) for name in scenarios]
        base = runway_for_display(forecast)
        return enforce_model(narrative, views, measured=base if base.months is not None else None)

    except Exception as exc:
        # The template is the product's no-AI mode, not a stand-in for a bug: a wrong keyword argument used to
        # turn every "AI" narrative into this template with one WARNING nobody read (ReasoningLoop, same shape).
        _template_or_raise("llm.forecast_narrative", exc)
        return _budget_note(exc, _forecast_narrative_template(forecast))


# ── Helper ────────────────────────────────────────────────────────────────────



