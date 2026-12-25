"""
NL → Simulation Bridge

Dogal dil sorgusunu uygun simulasyon motoruna yonlendirir.

Desteklenen intent'ler:
  simulation_headcount  : "5 muhendis isse alırsam ne olur?"
  simulation_marketing  : "Pazarlama butcesini 2 katina cikarsak?"
  simulation_cascade    : "Nakit 3 ayda biterse ne olur?"
  simulation_cost_cut   : "Giderleri %20 azaltırsak?"
  simulation_price      : "Fiyati %15 artırsak?"
  simulation_scenario   : "Kira ofisi kapatsak hibrite gecessek?"

DDIA: bu bridge bir "materialized view" gibi calisir.
NL query'yi parse eder, parametreleri cikarir, ilgili servise yonlendirir.
Sonucu kullaniciya Turkce olarak dondurur.

Kullanim:
    bridge = NLSimulationBridge()
    result = await bridge.process(
        query="5 muhendis isse alırsam 12 ayda ne olur?",
        org_id="org-123",
        job_id="cfo-456",
    )
    # result.simulation_type = "headcount"
    # result.answer = "5 mühendis eklenmesi durumunda..."
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.core.currency_totals import DEFAULT_BASE, fmt_money
from app.core.log_safe import exc_summary
from app.services.counterfactual_engine import (
    TOTAL_OPEX,
    CounterfactualEngine,
    CounterfactualInputsMissing,
    tl,
)
from app.services.nl_numbers import fold, read_question
from app.services.nl_simulation_needs import NeedsInput as _NeedsInput
from app.services.nl_simulation_needs import missing_assumptions, unclear_answers
from app.services.report_units import StoredCfoReport, stored_report_to_kurus

logger = logging.getLogger(__name__)

SIMULATION_FAILED_MESSAGE = (
    "Simülasyon şu an çalıştırılamadı, bu yüzden bir sonuç hesaplanmadı. Sorunuzu biraz sonra yeniden sorun; "
    "sorun sürerse destek ekibine yazın."
)


# The expense line a cost question names, by the words (folded) people use for it. None named: all operating expense.
_EXPENSE_WORDS: dict[str, str] = {
    "rent": r"\b(?:kira|ofis)", "salary": r"\b(?:maas|personel|ucret)", "marketing": r"\b(?:pazarlama|reklam|marketing)",
    "technology": r"\b(?:teknoloji|yazilim|abonelik)", "utilities": r"\b(?:elektrik|fatura|dogalgaz|yardimci gider)",
    "other_expense": r"\bdiger gider",
}
_CUT_VERB = re.compile(r"\b(?:azal|kes|dusur|kisit|kisar|indir|kapat|iptal|vazgec|tasarruf)")
_EXPENSE_NOUN = re.compile(r"(?:([a-z]+)\s+)?(?:gider|maliyet|harcama|masraf|cost)")
_ANY_EXPENSE = frozenset(
    ["tum", "butun", "toplam", "genel", "faaliyet", "isletme", "operasyonel", "sirket", "sirketin", "mevcut", "aylik",
     "yillik", "bu", "peki", "eger", "ya", "biz", "simdi", "acaba"]
)


def _expense_line(folded: str) -> tuple[str | None, str | None]:
    """The expense line a cut is about (None: all of them), or the question to ask when that is not clear.

    Only the words before the verb name the target: "giderleri azaltırsak personel etkilenir mi" cuts every line.
    """
    verb = _CUT_VERB.search(folded)
    target = folded[:verb.start()] if verb else folded
    named = [key for key, words in _EXPENSE_WORDS.items() if re.search(words, target)]
    if len(named) > 1:
        return None, "Birden çok gider kalemi yazdınız. Hangi gider kalemi azaltılacak?"
    if named:
        return named[0], None
    noun = _EXPENSE_NOUN.search(target)
    if noun and noun.group(1) and noun.group(1) not in _ANY_EXPENSE:
        return None, (
            "Hangi gider kaleminin azaltılacağını anlayamadım. Kira, maaş, pazarlama, teknoloji, yardımcı giderler, "
            "diğer gider ya da toplam gider yazar mısınız?"
        )
    return None, None


_ROLE_WORDS: tuple[tuple[str, str], ...] = (
    ("engineer", r"\b(?:muhendis|developer|yazilimci|backend|frontend|fullstack)"),
    ("sales", r"\b(?:satisci|satis (?:ekib|eleman|temsil|personel|kadro|uzman)|\d+ satis\b|sales|account|bdm)"),
    ("ops", r"\b(?:operasyon|destek|support|ops\b)"),
)
_ROLE_TR = {"engineer": "mühendis", "sales": "satış", "ops": "operasyon", "general": "genel"}


class IntentResult(str):
    """String subclass that also behaves as a (intent, confidence) tuple when unpacked."""
    confidence: float

    def __new__(cls, intent: str, confidence: float = 0.0):
        obj = str.__new__(cls, intent)
        obj.confidence = confidence
        return obj

    def __iter__(self):
        yield str(self)
        yield self.confidence

    def __getitem__(self, item):
        if item == 0:
            return str(self)
        if item == 1:
            return self.confidence
        return super().__getitem__(item)


# ── Simulasyon sorgu sonucu ────────────────────────────────────────────────────


@dataclass
class SimulationQueryResult:
    """NL sorgusu → simulasyon sonucu."""
    original_query:  str
    simulation_type: str      # "headcount" | "marketing" | "cascade" | "cost_cut" | "price" | "unknown"
    intent_confidence: float  # 0-1
    extracted_params: dict[str, Any]
    simulation_result: dict[str, Any] | None
    answer:          str      # Turkce aciklama
    follow_up_questions: list[str]
    error:           str | None = None




# ── NL Simulation Bridge ──────────────────────────────────────────────────────

class NLSimulationBridge:
    """
    NL sorgusu → simulasyon motoru koprusu.

    Adimlar:
      1. Intent classification (rule-based, zero LLM cost)
      2. Entity extraction (sayi, yuzde, sure)
      3. Motor yonlendirme (CF engine veya cascade engine)
      4. Turkce yanit uretimi (LLM veya template)
    """

    # ── Intent tespiti ─────────────────────────────────────────────────────────

    _HEADCOUNT_PATTERNS = [
        r"(\d+)\s*(?:muhendis|mühendis|kisi|kişi|calisan|çalışan|personel|eleman|developer|yazilimci|yazılımcı|hire|işe\s*al|isse\s*al|alsak|alsam|alalım|alalim)",
        r"(?:kadro|headcount|ekip).{0,20}(?:artir|artır|buyut|büyüt|genislet|genişlet|ekle|al)",
        r"(?:yeni|ek).{0,10}(?:muhendis|mühendis|developer|yazilimci|yazılımcı|satis|satış)",
        r"(\d+)\s*(?:kisi|kişi|pers).{0,20}(?:cikar|çıkar|azalt|isik|layoff)",
        r"(?:kadro|headcount).{0,20}(?:azalt|kisalt|kısalt|dusur|düşür)",
    ]

    _MARKETING_PATTERNS = [
        r"(?:pazarlama|marketing|reklam|ads).{0,60}(?:artir|artır|yuksel|yüksel|artis|artış|\d+x|katina|katına)",
        r"(?:butce|bütçe|budget).{0,20}(?:pazarlama|marketing)",
        r"(?:roas|cac|musteri\s*edinme|müşteri\s*edinme).{0,20}(?:iyilestirsek|iyileştirsek|artirsa|artırsa)",
    ]

    _CASCADE_PATTERNS = [
        r"(?:nakit|para|cash).{0,20}(?:biterse|tukensek|tükensek|kalmazsa|kriz)",
        r"(?:runway|nakit\s*omru|nakit\s*ömrü).{0,20}(?:\d+|biterse)",
        r"(?:gelir|revenue).{0,20}(?:duserse|düşerse|azalirsa|azalırsa|kaybolursa)",
        r"(?:ayrılırsa|ayrilirsa|giderse|kaybetsek).{0,20}(?:cto|ceo|cfo|kto)",
        r"(?:kur|dolar|euro).{0,20}(?:artarsa|ciksa|çıksa|yukselirse|yükselirse)",
        r"(?:enflasyon|inflation).{0,20}(?:\d+|artarsa|devam)",
    ]

    _COST_CUT_PATTERNS = [
        r"(?:gider|maliyet|cost|harcama).{0,20}(?:azalt|kes|dusur|düşür|duşür|kisit|kısıt)",
        r"(?:%\d+|yuzde\s*\d+|yüzde\s*\d+).{0,20}(?:tasarruf|kes|azalt)",
        r"(?:ofis|kira|yazilim|yazılım|abonelik).{0,20}(?:kapat|iptal|vazgec|vazgeç)",
    ]

    _PRICE_PATTERNS = [
        r"(?:fiyat|price|ucret|ücret|abonelik).{0,20}(?:artir|artır|yuksel|yüksel|zam|raise)",
        r"(?:%\d+|yuzde\s*\d+|yüzde\s*\d+).{0,20}(?:fiyat|zam|artis|artış)",
    ]


    def classify_intent(self, query: str) -> IntentResult:
        """Intent siniflandir ve guven skoru dondur."""
        q = (query or "").replace("İ", "i").replace("I", "ı").replace("Ş", "ş").replace("Ğ", "ğ").replace("Ü", "ü").replace("Ö", "ö").replace("Ç", "ç").lower().strip()
        if not q:
            return IntentResult("unknown", 0.0)

        checks = [
            ("headcount", self._HEADCOUNT_PATTERNS, 0.85),
            ("cascade",   self._CASCADE_PATTERNS,   0.80),
            ("marketing", self._MARKETING_PATTERNS, 0.80),
            ("cost_cut",  self._COST_CUT_PATTERNS,  0.75),
            ("price",     self._PRICE_PATTERNS,     0.75),
        ]

        for intent, patterns, base_conf in checks:
            for pattern in patterns:
                if re.search(pattern, q, re.IGNORECASE):
                    return IntentResult(intent, base_conf)

        return IntentResult("unknown", 0.0)

    def extract_entities(self, query: str, intent: str | None = None) -> dict[str, Any]:
        """Extract entity parameters from query for compatibility."""
        if intent is None:
            intent = self.classify_intent(query)
        params = self.extract_params(query, str(intent))
        if "count" in params:
            params["headcount_delta"] = params["count"]
        if "pct" in params:
            params["increase_pct"] = params["pct"]
            params["budget_increase_pct"] = params["pct"]
        return params

    def extract_params(self, query: str, intent: str) -> dict[str, Any]:
        """Sorgudan sayisal parametreler cikar."""
        q      = (query or "").replace("İ", "i").replace("I", "ı").replace("Ş", "ş").replace("Ğ", "ğ").replace("Ü", "ü").replace("Ö", "ö").replace("Ç", "ç").lower()
        # Numbers: read by one rule; what can be read in two ways is returned as a question (`_questions`).
        read = read_question(query, intent)
        params: dict[str, Any] = dict(read.params)
        questions = dict(read.questions)
        folded = fold(query or "")

        if intent == "cost_cut":
            line, unclear_line = _expense_line(folded)
            if unclear_line:
                questions["category"] = unclear_line
            elif line:
                params["category"] = line

        if intent == "headcount":
            role = next((r for r, words in _ROLE_WORDS if re.search(words, folded)), None)
            if role:
                params["role_type"] = role
        if questions:
            params["_questions"] = questions

        # Cascade tetikleyici
        if intent == "cascade":
            if any(w in q for w in ["nakit", "para", "cash", "runway"]):
                params["trigger"] = "cash_crisis"
            elif any(w in q for w in ["gelir", "revenue", "satis"]):
                params["trigger"] = "revenue_drop"
            elif any(w in q for w in ["ayrılırsa", "giderse", "cto", "ceo", "cfo"]):
                params["trigger"] = "key_person_loss"
            elif any(w in q for w in ["kur", "dolar", "enflasyon"]):
                params["trigger"] = "market_shock"

        return params

    # ── Motor yonlendirme ──────────────────────────────────────────────────────

    async def _run_headcount_simulation(
        self,
        params:  dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        from app.services.multidomain_counterfactual import get_multidomain_cf

        engine = get_multidomain_cf(
            pnl      = context.get("pnl"),
            cashflow = context.get("cashflow"),
            forecast = context.get("forecast"),
            chro_data = context.get("chro"),
            cto_data  = context.get("cto"),
        )
        result = engine.analyze_headcount_change(
            delta        = params["count"],     # signed: people leaving are negative
            role_type    = params.get("role_type", "general"),
            horizon_months = 12,
        )
        return result.to_dict()

    async def _run_marketing_simulation(
        self,
        params:  dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        from app.services.multidomain_counterfactual import get_multidomain_cf

        # The budget and the ROAS are the user's assumptions: stated in the question, never defaulted.
        budget_inc    = params["amount_try"]
        expected_roas = params["expected_roas"]

        engine = get_multidomain_cf(
            pnl      = context.get("pnl"),
            cashflow = context.get("cashflow"),
            cmo_data = context.get("cmo"),
        )
        result = engine.analyze_marketing_investment(
            monthly_increase_try = budget_inc,
            expected_roas        = expected_roas,
        )
        return result.to_dict()

    async def _run_cascade_simulation(
        self,
        params:  dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        from app.services.cascade_simulator import (
            CascadeInputsMissing,
            TriggerType,
            get_cascade_simulator,
        )

        trigger_map  = {
            "cash_crisis":      TriggerType.CASH_CRISIS,
            "revenue_drop":     TriggerType.REVENUE_DROP,
            "key_person_loss":  TriggerType.KEY_PERSON_LOSS,
            "market_shock":     TriggerType.MARKET_SHOCK,
        }
        trigger = trigger_map[params["trigger"]]

        # That engine reads a period total as lira and as twelve months. The context is kuruş and covers the months it
        # covers, so it is handed the month's own figures (its keyword amounts are kuruş), or nothing.
        pnl     = context.get("pnl") or {}
        base    = CounterfactualEngine(pnl=pnl, cashflow=context.get("cashflow"))
        monthly: dict[str, Any] = {}
        if not base.basis.missing:
            if "gelir" not in base.absent:
                monthly["monthly_revenue"] = base.monthly_revenue * 100
            if "gider" not in base.absent:
                monthly["monthly_opex"] = base.monthly_opex * 100

        sim = get_cascade_simulator(
            pnl      = {"net_margin": pnl.get("net_margin")},
            forecast = context.get("forecast"),
            chro_data = context.get("chro"),
            cto_data  = context.get("cto"),
            cmo_data  = context.get("cmo"),
            **{**monthly, **(context.get("measured") or {})},
        )

        # Scenario parameters are the user's assumptions, taken from the question and never defaulted.
        kwargs: dict[str, Any] = {}
        if trigger == TriggerType.CASH_CRISIS:
            kwargs["runway_months"] = params["months"]
        elif trigger == TriggerType.REVENUE_DROP:
            kwargs["drop_pct"] = params["pct"]
        elif trigger == TriggerType.KEY_PERSON_LOSS:
            kwargs["role"] = params["role_type"]

        try:
            result = sim.simulate(trigger, **kwargs)
        except CascadeInputsMissing as exc:
            raise _NeedsInput([*exc.missing, *base.basis.missing]) from exc
        return result.to_dict()

    async def _run_cost_cut_simulation(
        self,
        params:  dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        from app.services.counterfactual_engine import get_counterfactual_engine

        engine = get_counterfactual_engine(
            pnl      = context.get("pnl"),
            cashflow = context.get("cashflow"),
            forecast = context.get("forecast"),
        )
        # The line the question names, or every operating expense line; never one picked for the user.
        result = engine.simulate_cost_reduction(
            target_category = params.get("category", TOTAL_OPEX),
            reduction_pct   = params["pct"],
        )
        return result.to_dict()

    async def _run_price_simulation(
        self,
        params:  dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        from app.services.counterfactual_engine import get_counterfactual_engine

        engine = get_counterfactual_engine(
            pnl      = context.get("pnl"),
            cashflow = context.get("cashflow"),
        )
        result = engine.simulate_price_increase(
            increase_pct        = params["pct"],
            churn_rate_increase = params["churn_pct"],
        )
        return result.to_dict()

    # ── Yanit uretimi ──────────────────────────────────────────────────────────

    def _build_answer(self, intent: str, params: dict[str, Any], result: dict[str, Any]) -> str:
        """Simulasyon sonucundan Turkce yanit uret."""
        baz: dict[str, Any] = next((x for x in result.get("scenarios", []) if x.get("name") == "baz"), {})
        if intent == "headcount":
            answer = (
                f"{params['count']:+d} kişi ({_ROLE_TR[params.get('role_type', 'general')]}) değişiminin 12 aylık "
                f"net etkisi (tahmini): **{tl(baz['net_financial_impact_try'])}**. {result.get('executive_summary', '')}"
            )

        elif intent == "cascade":
            score    = baz.get("overall_risk_score", 0)
            recovery = baz.get("recovery_months", 0)
            answer  = (
                f"Bu risk senaryosunda genel risk skoru **{score:.0f}/100**. "
                f"Tahmini toparlanma: {recovery:.0f} ay. "
                f"{result.get('executive_summary', '')}"
            )

        elif intent == "marketing":
            answer = (
                f"Pazarlama yatırımının 12 aylık net etkisi (tahmini): **{tl(baz['net_financial_impact_try'])}**. "
                f"{result.get('executive_summary', '')}"
            )

        elif intent in ("cost_cut", "price"):
            net  = result["base_net_impact"]     # kuruş (see CounterfactualResult.to_dict)
            be   = result.get("breakeven_months")
            answer = (
                f"{'Maliyet kesintisi' if intent == 'cost_cut' else 'Fiyat artışı'} analizi tamamlandı. "
                f"12 aylık net etki (tahmini): **{fmt_money(net, DEFAULT_BASE)}**. "
                + (f"Break-even: {be:.1f} ay. " if be else "")
                + result.get("recommendation", "")
            )
        else:
            answer = "Simulasyon tamamlandı. Detaylar icin sonuclara bakiniz."

        return answer

    def _build_follow_ups(self, intent: str, params: dict[str, Any]) -> list[str]:
        """Takip sorulari oner."""
        suggestions: dict[str, list[str]] = {
            "headcount": [
                "Bu senaryonun CHRO üzerindeki etkisi nedir?",
                "Hangi roller öncelikli işe alınmalı?",
                "Farklı bir onboarding süresi ile ne değişir?",
            ],
            "cascade": [
                "En kötü senaryoda neleri yapabiliriz?",
                "Hangi maliyet kalemleri hızla kesilebilir?",
                "Bu riski azaltmak için ne kadar süre var?",
            ],
            "marketing": [
                "Hangi kanal en yüksek ROAS sağlıyor?",
                "Organik büyümeye odaklanırsak ne olur?",
                "Mevcut müşteri retention'ına yatırsak?",
            ],
            "cost_cut": [
                "Hangi gider kalemlerini kesmek en güvenli?",
                "Bu kesintinin çalışan moraline etkisi?",
                "6 ay yerine 12 ay vadede hesaplarsak?",
            ],
        }
        return suggestions.get(intent, ["Farklı bir senaryo denemek ister misiniz?"])

    # ── Ana işlem metodu ───────────────────────────────────────────────────────

    async def process(
        self,
        query:   str,
        org_id:  str,
        job_id:  str | None = None,
        context: dict[str, Any] | None = None,
    ) -> SimulationQueryResult:
        """
        NL sorguyu isle, simulasyon calistir, Turkce yanit dondur.

        context: CFO sonuclari (pnl, cashflow, forecast: KURUS; chro, cto, cmo). Verilmezse sirketin kayitli
        raporu okunur ve `report_units` ile kurusa cevrilir.
        """
        # 1. Intent sınıflandır
        intent, confidence = self.classify_intent(query)

        if intent == "unknown":
            return SimulationQueryResult(
                original_query     = query,
                simulation_type    = "unknown",
                intent_confidence  = 0.0,
                extracted_params   = {},
                simulation_result  = None,
                answer             = (
                    "Bu soruyu bir simülasyon olarak yorumlayamadım. "
                    "Örnek: 'Nakit 3 ayda biterse ne olur?' veya "
                    "'5 mühendis işe alırsam 12 ayda ne olur?'"
                ),
                follow_up_questions = [
                    "Nakit krizi senaryosu için soru sorun",
                    "İşe alım etkisini analiz edin",
                    "Pazarlama bütçesi değişikliği sorun",
                ],
            )

        # 2. Parametreleri cikar
        params = self.extract_params(query, intent)

        # 3. Context'i yukle (yoksa CompanyContext'ten)
        if context is None and org_id:
            try:
                context = await self._load_context(org_id)
            except (SQLAlchemyError, OSError) as exc:
                # The read failed: that is not "the company has no data", and the answer must not say so.
                logger.error("NL simülasyon: şirket verisi okunamadı org=%s err=%s", org_id, exc_summary(exc))
                return SimulationQueryResult(
                    original_query     = query,
                    simulation_type    = intent,
                    intent_confidence  = confidence,
                    extracted_params   = {k: v for k, v in params.items() if not k.startswith("_")},
                    simulation_result  = None,
                    answer             = SIMULATION_FAILED_MESSAGE,
                    follow_up_questions = [],
                    error              = SIMULATION_FAILED_MESSAGE,
                )
        context = context or {}

        # 4. Simulasyonu calistir. An assumption the question does not state is asked for, never filled in.
        # A number that can be read in two ways is asked about first, in its own words.
        unclear = unclear_answers(intent, params)
        needed  = missing_assumptions(intent, {**params, **dict.fromkeys(unclear)})
        if needed or unclear:
            return SimulationQueryResult(
                original_query     = query,
                simulation_type    = intent,
                intent_confidence  = confidence,
                extracted_params   = {k: v for k, v in params.items() if not k.startswith("_")},
                simulation_result  = None,
                answer             = " ".join([
                    *unclear.values(),
                    *(["Bu simülasyon için şunları belirtmelisiniz: " + ", ".join(needed) + "."] if needed else []),
                ]),
                follow_up_questions = [],
            )
        try:
            sim_runners = {
                "headcount": self._run_headcount_simulation,
                "marketing": self._run_marketing_simulation,
                "cascade":   self._run_cascade_simulation,
                "cost_cut":  self._run_cost_cut_simulation,
                "price":     self._run_price_simulation,
            }
            runner         = sim_runners.get(intent)
            sim_result     = await runner(params, context) if runner else None
            answer         = self._build_answer(intent, params, sim_result or {})
            follow_ups     = self._build_follow_ups(intent, params)

            return SimulationQueryResult(
                original_query     = query,
                simulation_type    = intent,
                intent_confidence  = confidence,
                extracted_params   = {k: v for k, v in params.items() if not k.startswith("_")},
                simulation_result  = sim_result,
                answer             = answer,
                follow_up_questions = follow_ups,
            )

        except (_NeedsInput, CounterfactualInputsMissing) as exc:
            return SimulationQueryResult(
                original_query     = query,
                simulation_type    = intent,
                intent_confidence  = confidence,
                extracted_params   = {k: v for k, v in params.items() if not k.startswith("_")},
                simulation_result  = None,
                answer             = "Hesaplanamıyor, şirket verisinde eksik: " + ", ".join(exc.missing) + ".",
                follow_up_questions = [],
            )

    async def _load_context(self, org_id: str) -> dict[str, Any]:
        """The company's last results; the stored CFO report (lira) in kuruş, as the engines read it."""
        from app.services.company_context import get_company_context

        ctx   = await get_company_context(org_id)
        cfo   = ctx.last_cfo_result or {}
        kurus = stored_report_to_kurus(StoredCfoReport(cfo.get("dashboard") or cfo))
        return {
            "pnl":      kurus.get("pnl"),
            "cashflow": kurus.get("cashflow"),
            "forecast": kurus.get("forecast"),
            "chro":     ctx.last_chro_result,
            "cto":      ctx.last_cto_result,
            "cmo":      ctx.last_cmo_result,
        }


# ── Public factory ─────────────────────────────────────────────────────────────

def get_nl_simulation_bridge() -> NLSimulationBridge:
    return NLSimulationBridge()
