"""
OKR Tracking Agent — derives OKR status from CFO + CTO pipeline outputs.

Enhancements:
- Weighted scoring: strategic importance weights per objective
- Momentum analysis: acceleration/deceleration trend indicators
- Confidence intervals on progress estimates
- Risk-adjusted scoring for cross-functional dependencies
- Turkish narrative with professional language

Design:
  - No external data input required — infers OKRs automatically from
    financial_summary and tech_summary already in CEOState.
  - Callers can also pass explicit okr_definitions for more precise tracking.
  - Pure-computation functions (_infer_okrs, _score_kr, _momentum_score) are LLM-free.
  - run_okr_agent() optionally enriches with LLM narrative summary.

OKR schema produced:
  {
    "objectives": [
      {
        "id": "fin_growth",
        "title": "Drive Revenue Growth",
        "owner": "CFO",
        "weight": 0.25,                    # Strategic importance (sum=1.0)
        "key_results": [
          {
            "kr": "Achieve 15% net margin",
            "target": 0.15,
            "actual": 0.08,
            "unit": "ratio",
            "status": "at_risk",           # not_measured when actual is null
            "measured": true,
            "progress_pct": 53,            # null when not measured
            "momentum": 0.02,              # Change from prior period
            "confidence": 0.85,
            "data_freshness_days": 3,     # measured org age — null = unknown
            "data_freshness_source": "org",  # org | unknown
          }
        ],
        "overall_status": "at_risk",       # not_measured when no key result was
        "measured": true,
        "measured_key_results": 1,
        "total_key_results": 1,
        "score": 0.53,                     # measured key results only; null = none
        "weighted_score": 0.132,           # score * weight; null when score is
        "momentum": "accelerating",        # up | flat | decelerating
      }
    ],
    "period": "2024-Q2",
    "company_weighted_okr_score": 0.68,   # Measured objectives only, weights rescaled to them; null = none
    "measured_objectives": 1,
    "total_objectives": 1,
    "generated_at": "2024-07-18T...",
    "narrative": "...",
  }
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from app.agents.narrative_guard import labels_skipped_ai_step
from app.services.job_state import step_failed_message
from app.services.runway_display import view_from_fin

logger = logging.getLogger(__name__)


# A key result, or an objective, nobody measured: neither a success nor a failure.
NOT_MEASURED = "not_measured"


# ─────────────────────────────────────────────────────────────────────────────
# Scoring Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _score_kr(actual: float | None, target: float, higher_is_better: bool = True) -> float | None:
    """
    Return progress as 0.0–1.0.
    - If actual is None → None (not measured, which is not a zero)
    - Special case: target=0 with lower_is_better means "zero is the goal"
      → score 1.0 if actual==0, else 0.0
    - Clamps at 1.0 (can't exceed target)
    """
    if actual is None:
        return None
    if target == 0:
        if not higher_is_better:
            return 1.0 if actual == 0.0 else 0.0
        return 0.0
    ratio = actual / target
    if not higher_is_better:
        ratio = target / actual if actual > 0 else 1.0
    return max(0.0, min(1.0, ratio))


def _status_from_score(score: float | None) -> str:
    """Map 0–1 score to OKR status label (Turkish-ready)."""
    if score is None:
        return NOT_MEASURED
    if score >= 1.0:
        return "achieved"
    if score >= 0.7:
        return "on_track"
    if score >= 0.4:
        return "at_risk"
    return "off_track"


def _momentum_score(current: float | None, previous: float | None) -> tuple[float, str]:
    """
    Calculate momentum (velocity of change).
    Returns: (momentum_value, momentum_label)

    momentum_value: -1.0 to +1.0 (negative = decelerating, positive = accelerating)
    momentum_label: "decelerating" | "flat" | "accelerating"
    """
    if current is None or previous is None:
        return 0.0, "unknown"

    delta = current - previous
    if abs(delta) < 0.02:
        return 0.0, "flat"
    elif delta > 0:
        return min(1.0, delta * 5), "accelerating"
    else:
        return max(-1.0, delta * 5), "decelerating"


def _confidence_from_data_freshness(
    days_since_update: int | None = None,
    data_quality: str | None = None,
) -> float:
    """
    Estimate confidence based on data recency and quality.
    - Freshness: 0 days = 1.0, 30 days = 0.8, 90+ days = 0.5
    - Quality: "high" = +0.1, "low" = -0.15
    """
    if days_since_update is None:
        days_since_update = 0

    if days_since_update <= 0:
        conf = 1.0
    elif days_since_update <= 7:
        conf = 0.95
    elif days_since_update <= 30:
        conf = 0.85
    elif days_since_update <= 60:
        conf = 0.70
    else:
        conf = 0.55

    if data_quality == "high":
        conf = min(1.0, conf + 0.10)
    elif data_quality == "low":
        conf = max(0.0, conf - 0.15)

    return round(conf, 2)


def _overall_status(key_results: list[dict[str, Any]]) -> tuple[str, float | None]:
    """Aggregate status + score from the measured key results; (not_measured, None) when there are none."""
    scores = [kr["progress_pct"] / 100.0 for kr in key_results if kr["progress_pct"] is not None]
    if not scores:
        return NOT_MEASURED, None
    avg = sum(scores) / len(scores)
    status = _status_from_score(avg)
    if status == "achieved" and len(scores) < len(key_results):
        # The part that was measured is complete; the objective is not proven to be.
        status = "on_track"
    return status, round(avg, 3)


def _company_score(objectives: list[dict[str, Any]]) -> float | None:
    """Weighted average over the measured objectives, their weights rescaled to 1. None when none was measured."""
    measured = [o for o in objectives if o["score"] is not None]
    total_weight = float(sum(o["weight"] for o in measured))
    if total_weight <= 0:
        return None
    return round(float(sum(o["score"] * o["weight"] for o in measured)) / total_weight, 3)


def _measured_cross_risks(state: dict[str, Any]) -> list[dict[str, Any]] | None:
    """
    The cross-domain risks, or None when nobody could have found any.

    An empty list is a real "no risk" only if a rule of `synthesis_agent._detect_cross_risks` had data to look at.
    Each of them reads two domains: finance with another one, or compliance with operations.
    """
    risks: list[dict[str, Any]] | None = state.get("cross_risks")
    if risks or risks is None:
        return risks or None

    def measured(summary_key: str, score_key: str) -> bool:
        summary = state.get(summary_key) or {}
        # A domain that ran and read nothing carries its overall score as null.
        return bool(summary) and summary.get(score_key, 0) is not None

    compliance = measured("compliance_summary", "overall_health_score")
    ops = measured("ops_summary", "overall_ops_score")
    beside_finance = (
        compliance
        or ops
        or measured("tech_summary", "overall_health_score")
        or measured("marketing_summary", "overall_marketing_score")
        or measured("risk_summary", "enterprise_risk_score")
        or measured("audit_summary_condensed", "audit_health_score")
    )
    if (state.get("financial_summary") and beside_finance) or (compliance and ops):
        return risks
    return None


# ─────────────────────────────────────────────────────────────────────────────
# OKR Inference
# ─────────────────────────────────────────────────────────────────────────────

def _infer_okrs(
    financial_summary: dict[str, Any] | None,
    tech_summary: dict[str, Any] | None,
    cross_risks: list[dict[str, Any]] | None,
    period: str | None,
    okr_definitions: list[dict[str, Any]] | None = None,
    freshness: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Derive standard OKRs from CFO + CTO outputs.
    Now includes strategic weights and momentum tracking.

    `cross_risks`: None = not assessed, [] = assessed and none found.
    """
    fin   = financial_summary or {}
    tech  = tech_summary or {}

    # The summaries store 0 for a figure nobody computed and name it here.
    fin_missing  = set(fin.get("figures_not_computed") or ())
    tech_missing = set(tech.get("figures_not_computed") or ())

    # Pull metrics
    net_margin          = None if "net_margin" in fin_missing else fin.get("net_margin")
    revenue_cents       = fin.get("revenue_cents")
    cash_runway_months  = fin.get("cash_runway_months")
    forecast_12m_cents  = fin.get("forecast_base_12m_cents")
    fin.get("prev_net_margin")

    infra_waste_cents   = tech.get("infra_waste_cents")
    infra_cost_cents    = tech.get("infra_cost_cents")
    debt_score          = None if "debt_score" in tech_missing else tech.get("debt_score")
    mttr_hours          = tech.get("mttr_hours")
    avg_velocity        = None if "avg_velocity" in tech_missing else tech.get("avg_velocity")
    prev_mttr_hours     = tech.get("prev_mttr_hours")

    critical_risk_count = (
        None if cross_risks is None
        else float(sum(1 for r in cross_risks if r.get("severity") == "critical"))
    )

    # ── Strategic weights (sum = 1.0) ──────────────────────────────────────────
    # Higher weight = more strategic importance for this company
    weights = {
        "fin_profitability": 0.25,   # Sustainability
        "fin_growth":        0.15,   # Revenue expansion
        "tech_reliability":  0.20,   # Operational resilience
        "tech_efficiency":   0.15,   # Cost optimization
        "team_velocity":     0.15,   # Execution capability
        # Remaining 10% reserved for emergent objectives
    }

    # ── Default OKR definitions with strategic weights ───────────────────────
    defaults: dict[str, dict[str, Any]] = {
        "fin_profitability": {
            "title":   "Sürdürülebilir Kârlılığı Sağla",
            "owner":   "CFO",
            "weight":  weights["fin_profitability"],
            "krs": [
                {
                    "kr":               "Net marj ≥ 15%",
                    "target":           0.15,
                    "actual":           net_margin,
                    "unit":             "oran",
                    "higher_is_better": True,

                },
                {
                    "kr":               "Nakit pisti ≥ 12 ay",
                    "target":           12.0,
                    "actual":           cash_runway_months,
                    "actual_basis":     view_from_fin(fin).text(),
                    "unit":             "ay",
                    "higher_is_better": True,

                },
            ],
        },
        "fin_growth": {
            "title":   "Gelir Büyümesini Sürükle",
            "owner":   "CFO",
            "weight":  weights["fin_growth"],
            "krs": [
                {
                    "kr":               "12 aylık tahmin ≥ gelirin %110'u",
                    "target":           1.10,
                    "actual":           (forecast_12m_cents / revenue_cents)
                                        if (forecast_12m_cents and revenue_cents and revenue_cents > 0)
                                        else None,
                    "unit":             "oran",
                    "higher_is_better": True,

                },
            ],
        },
        "tech_reliability": {
            "title":   "Mühendislik Güvenilirliğini İyileştir",
            "owner":   "CTO",
            "weight":  weights["tech_reliability"],
            "krs": [
                {
                    "kr":               "MTTR ≤ 2 saat",
                    "target":           2.0,
                    "actual":           mttr_hours,
                    "unit":             "saat",
                    "higher_is_better": False,

                    "prev_actual":      prev_mttr_hours,
                },
                {
                    "kr":               "Sıfır kritik çapraz alan riski",
                    "target":           0.0,
                    "actual":           critical_risk_count,
                    "unit":             "sayı",
                    "higher_is_better": False,

                },
            ],
        },
        "tech_efficiency": {
            "title":   "Altyapı İsrafını Azalt",
            "owner":   "CTO",
            "weight":  weights["tech_efficiency"],
            "krs": [
                {
                    "kr":               "Altyapı israfı ≤ cost'un %10'u",
                    "target":           0.10,
                    "actual":           (infra_waste_cents / infra_cost_cents)
                                        if (infra_waste_cents is not None and infra_cost_cents and infra_cost_cents > 0)
                                        else None,
                    "unit":             "oran",
                    "higher_is_better": False,

                },
                {
                    "kr":               "Teknik borç skoru ≤ 4 (0–10 scale)",
                    "target":           4.0,
                    "actual":           debt_score,
                    "unit":             "skor",
                    "higher_is_better": False,

                },
            ],
        },
        "team_velocity": {
            "title":   "Mühendislik Hızını Artır",
            "owner":   "Engineering",
            "weight":  weights["team_velocity"],
            "krs": [
                {
                    "kr":               "Ortalama sprint hızı ≥ 40 puan",
                    "target":           40.0,
                    "actual":           avg_velocity,
                    "unit":             "puan/sprint",
                    "higher_is_better": True,

                },
            ],
        },
    }

    # Apply custom okr_definitions overrides if provided
    if okr_definitions:
        for defn in okr_definitions:
            obj_id = defn.get("id")
            if obj_id and obj_id in defaults:
                for override_kr in (defn.get("key_results") or []):
                    for default_kr in defaults[obj_id]["krs"]:
                        if default_kr["kr"] == override_kr.get("kr"):
                            if "target" in override_kr:
                                default_kr["target"] = override_kr["target"]

    # One measured org age for every KR — the old per-KR hard-coded days
    # (7/14/30…) pretended to be measurements; they were fiction. Unknown
    # must not read as "very confident": neutral 0.5, source "unknown".
    f_days = freshness.get("days") if freshness else None
    f_quality = freshness.get("quality", "unknown") if freshness else "unknown"
    if f_days is not None:
        confidence = _confidence_from_data_freshness(
            days_since_update=f_days, data_quality=f_quality
        )
        f_source = "org"
    else:
        confidence = 0.5
        f_source = "unknown"

    # ── Build scored objectives with momentum ─────────────────────────────────
    objectives: list[dict[str, Any]] = []
    for obj_id, obj_def in defaults.items():
        krs_out: list[dict[str, Any]] = []
        for kr_def in obj_def["krs"]:
            score = _score_kr(
                actual=kr_def["actual"],
                target=kr_def["target"],
                higher_is_better=kr_def["higher_is_better"],
            )

            # Momentum: compare actual vs previous actual
            momentum_val, momentum_label = _momentum_score(
                kr_def.get("actual"),
                kr_def.get("prev_actual"),
            )

            krs_out.append({
                "kr":           kr_def["kr"],
                "target":       kr_def["target"],
                "actual":       kr_def["actual"],
                "unit":         kr_def["unit"],
                "status":       _status_from_score(score),
                "measured":     score is not None,
                "progress_pct": None if score is None else round(score * 100),
                "momentum":     round(momentum_val, 3),
                "momentum_label": momentum_label,
                "confidence":            confidence,
                "data_freshness_days":   f_days,
                "data_freshness_source": f_source,
            })

        overall_status, avg_score = _overall_status(krs_out)
        weight = obj_def.get("weight", 0.20)
        weighted_score = None if avg_score is None else round(avg_score * weight, 3)

        # Objective-level momentum, from the key results that have a previous value to compare with
        obj_momentum_vals = [kr["momentum"] for kr in krs_out if kr["momentum_label"] != "unknown"]
        if obj_momentum_vals:
            obj_momentum = sum(obj_momentum_vals) / len(obj_momentum_vals)
            obj_momentum_label = (
                "accelerating" if obj_momentum > 0.05
                else "decelerating" if obj_momentum < -0.05
                else "flat"
            )
        else:
            obj_momentum = 0.0
            obj_momentum_label = "unknown"

        objectives.append({
            "id":               obj_id,
            "title":            obj_def["title"],
            "owner":            obj_def["owner"],
            "weight":           weight,
            "key_results":      krs_out,
            "overall_status":   overall_status,
            "measured":         avg_score is not None,
            "measured_key_results": sum(1 for kr in krs_out if kr["measured"]),
            "total_key_results":    len(krs_out),
            "score":            avg_score,
            "weighted_score":   weighted_score,
            "momentum":         round(obj_momentum, 3),
            "momentum_label":   obj_momentum_label,
        })

    return objectives


# ─────────────────────────────────────────────────────────────────────────────
# OKR Narrative (with momentum & weighted scores)
# ─────────────────────────────────────────────────────────────────────────────

def _score_text(score: float | None) -> str:
    return "Veri yok" if score is None else f"{score:.0%}"


@labels_skipped_ai_step
async def _generate_okr_narrative(
    objectives: list[dict[str, Any]],
    period: str | None,
    company_weighted_score: float | None,
    settings: Any,
) -> str:
    """Generate Türkçe OKR summary with weighted scores and momentum."""
    unmeasured = [o for o in objectives if o["overall_status"] == NOT_MEASURED]
    if objectives and len(unmeasured) == len(objectives):
        # Nothing to narrate, so no model is asked to.
        return f"Veri yok: {len(objectives)} hedefin hiçbiri ölçülmedi."
    try:
        from app.platform.model_gateway import complete_text

        achieved  = [o for o in objectives if o["overall_status"] == "achieved"]
        on_track  = [o for o in objectives if o["overall_status"] == "on_track"]
        at_risk   = [o for o in objectives if o["overall_status"] == "at_risk"]
        off_track = [o for o in objectives if o["overall_status"] == "off_track"]

        accel = len([o for o in objectives if o.get("momentum_label") == "accelerating"])
        decel = len([o for o in objectives if o.get("momentum_label") == "decelerating"])

        summary_lines = []
        for obj in objectives:
            kr_lines = ", ".join(
                f"{kr['kr']} (Veri yok — ölçülmedi)" if kr["progress_pct"] is None
                else f"{kr['kr']} ({kr['progress_pct']}% — {kr['status']})"
                for kr in obj["key_results"]
            )
            summary_lines.append(
                f"• {obj['title']} [{obj['overall_status']} — {obj['momentum_label']:12}] "
                f"(W={obj['weight']:.0%}): {kr_lines}"
            )

        prompt = (
            f"Dönem: {period or 'mevcut'}\n"
            f"Ağırlıklandırılmış OKR Skoru: {_score_text(company_weighted_score)} "
            f"({len(objectives)} hedeften ölçülen: {len(objectives) - len(unmeasured)})\n\n"
            "OKR Özetleri:\n" + "\n".join(summary_lines) + "\n\n"
            f"İstatistik: {len(achieved)} tamamlandı, {len(on_track)} yolunda, "
            f"{len(at_risk)} riskli, {len(off_track)} geride, {len(unmeasured)} ölçülmedi (veri yok).\n"
            f"Momentum: {accel} hızlanıyor, {decel} yavaşlıyor.\n\n"
            "Türkçe olarak 3-4 cümlelik yönetici OKR güncellemesi yaz. "
            "Nelerin iyi gittiğini, nelerin riskli olduğunu, momentum trendlerini ve "
            "yapılması gereken tek en önemli eylemi belirt. Sade ve doğrudan yaz. "
            "Verisi olmayan sonuçları başarı, başarısızlık ya da sıfır sayma; yalnızca ölçülmediklerini söyle."
        )

        return (await complete_text(
            task="short_narrative",
            system_prompt="Sen Türkçe olarak kısa, öz ve aksiyon odaklı OKR durum güncellemeleri yazan deneyimli yönetim danışmanısın.",
            prompt=prompt,
            max_tokens=450,
        )).strip()

    except Exception as exc:
        logger.warning("OKR narrative generation failed: %s", exc)
        # Fallback: rule-based summary
        achieved_titles  = [o["title"] for o in objectives if o["overall_status"] == "achieved"]
        at_risk_titles   = [o["title"] for o in objectives if o["overall_status"] == "at_risk"]
        off_track_titles = [o["title"] for o in objectives if o["overall_status"] == "off_track"]
        accel_titles     = [o["title"] for o in objectives if o.get("momentum_label") == "accelerating"]
        [o["title"] for o in objectives if o.get("momentum_label") == "decelerating"]

        parts: list[str] = []
        if achieved_titles:
            parts.append(f"Tamamlanan: {', '.join(achieved_titles)}.")
        if on_track_titles := [o["title"] for o in objectives if o["overall_status"] == "on_track"]:
            parts.append(f"Yolunda: {', '.join(on_track_titles)}.")
        if at_risk_titles:
            parts.append(f"Riskli: {', '.join(at_risk_titles)}.")
        if off_track_titles:
            parts.append(f"Geride: {', '.join(off_track_titles)}.")
        if unmeasured:
            parts.append(f"Veri yok (ölçülmedi): {', '.join(o['title'] for o in unmeasured)}.")
        if accel_titles:
            parts.append(f"Hızlanma trendi: {', '.join(accel_titles)}.")
        if not parts:
            parts.append("Tüm hedefler izleniyor.")
        return " ".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# Main Agent Entry Point
# ─────────────────────────────────────────────────────────────────────────────

async def _resolve_org_freshness(job_id: str | None) -> dict[str, Any] | None:
    """Real org data age for confidence — `None` (unknown) on any failure.

    A freshness value the agent cannot measure must not become a guess:
    unknown flows through as unknown and scores neutral.
    """
    if not job_id:
        return None
    try:
        from app.database import session_factory
        from app.models.analysis_job import AnalysisJob
        from app.services.freshness import org_age_summary

        async with session_factory()() as db:
            job = await db.get(AnalysisJob, job_id)
            if job is None or not job.org_id:
                return None
            return await org_age_summary(db, job.org_id)
    except Exception:
        logger.warning(
            "OKR freshness unavailable — proceeding with unknown",
            exc_info=True,
        )
        return None


async def run_okr_agent(
    state: dict[str, Any],
    config: dict,
) -> dict[str, Any]:
    """
    OKR Tracking Agent node for the CEO LangGraph.

    Enhancements:
    - Weighted scoring: strategic importance per objective
    - Momentum tracking: acceleration/deceleration indicators
    - Confidence intervals on estimates
    - Company-level weighted OKR score

    Reads: financial_summary, tech_summary, cross_risks, period
    Writes: okr_status (with weighted_score, momentum, confidence)
    """
    from app.agents.ceo.state import CEOStepLog

    logger.info("OKR agent: starting with momentum & weighted scoring")
    try:
        from app.config import get_settings
        settings = get_settings()

        objectives = _infer_okrs(
            financial_summary=state.get("financial_summary"),
            tech_summary=state.get("tech_summary"),
            cross_risks=_measured_cross_risks(state),
            period=state.get("period"),
            okr_definitions=state.get("okr_definitions"),
            freshness=await _resolve_org_freshness(state.get("job_id")),
        )

        # Compute company-level weighted OKR score
        company_weighted_score = _company_score(objectives)
        measured_objectives = sum(1 for obj in objectives if obj["measured"])

        narrative = await _generate_okr_narrative(
            objectives=objectives,
            period=state.get("period"),
            company_weighted_score=company_weighted_score,
            settings=settings,
        )

        okr_status: dict[str, Any] = {
            "objectives":              objectives,
            "period":                  state.get("period"),
            "company_weighted_okr_score": company_weighted_score,
            "measured_objectives":     measured_objectives,
            "total_objectives":        len(objectives),
            "generated_at":            datetime.now(UTC).isoformat(),
            "narrative":               narrative,
        }

        log = CEOStepLog(
            step="okr_agent",
            ok=True,
            detail=(
                f"{measured_objectives}/{len(objectives)} objectives measured; "
                f"weighted OKR: {_score_text(company_weighted_score)}"
            ),
            confidence=0.95,
        )

        logs = list(state.get("logs") or [])
        logs.append(log)
        return {**state, "okr_status": okr_status, "logs": logs}

    except Exception as exc:
        logger.exception("OKR agent failed: %s", exc)
        log = CEOStepLog(step="okr_agent", ok=False, detail=step_failed_message("Hedefler (OKR)"), confidence=0.0)
        logs = list(state.get("logs") or [])
        logs.append(log)
        return {**state, "logs": logs}
