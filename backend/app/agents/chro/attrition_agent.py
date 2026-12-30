"""
CHRO Attrition Agent

Analyzes employee turnover, churn rates, attrition by level/department, and replacement costs.
Pure calculation — no LLM required.
"""

import csv
import logging
from collections import Counter
from datetime import datetime
from typing import Any

from app.agents.chro.state import CHROState, CHROStepLog
from app.agents.narrative_guard import labels_skipped_ai_step
from app.core.financial import format_currency_try
from app.services.agent_figures import ASSUMED_REPLACEMENT_COST_TRY, REPLACEMENT_COST_NOTE
from app.services.job_state import step_failed_message

logger = logging.getLogger(__name__)

# Values (lowercase) that mark a non-voluntary departure — matched against
# either the structured departure_type column or the free-text reason.
INVOLUNTARY_MARKERS = frozenset({"termination", "fired", "involuntary", "layoff"})


def _parse_datetime(raw: str) -> datetime | None:
    """Parse datetime flexibly."""
    if not raw:
        return None
    try:
        for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"]:
            try:
                return datetime.strptime(raw.strip(), fmt)
            except ValueError:
                continue
    except Exception:
        pass
    return None


def _parse_attrition_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse attrition/departure CSV — flexible column detection."""
    if not csv_text or not csv_text.strip():
        return []

    lines = csv_text.strip().split("\n")
    if not lines:
        return []

    reader = csv.DictReader(lines)
    if not reader.fieldnames:
        return []

    def _col(*candidates: str) -> str | None:
        """Find first matching column name (case-insensitive)."""
        candidates_lower = [c.lower() for c in candidates]
        for field in reader.fieldnames or []:
            if field.lower() in candidates_lower:
                return field
        return None

    name_col = _col("name", "employee", "employee_name")
    level_col = _col("level", "seniority", "grade")
    dept_col = _col("department", "dept", "team")
    departure_col = _col("departure_date", "exit_date", "last_day", "date")
    # Documented dropzone format ships `tenure_years` — columns whose name
    # says "year" are converted to months below.
    tenure_col = _col("tenure", "tenure_months", "tenure_years", "months", "years_employed")
    reason_col = _col("reason", "departure_reason", "attrition_reason", "cause")
    type_col = _col("departure_type", "exit_type", "separation_type")
    replaced_col = _col("replaced", "replacement_hired", "backfilled")

    rows = []
    for i, row in enumerate(reader, start=1):
        try:
            name = (row.get(name_col) or f"Employee {i}").strip()
            level = (row.get(level_col) or "mid").strip().lower()
            dept = (row.get(dept_col) or "unknown").strip()
            reason = (row.get(reason_col) or "voluntary").strip().lower()
            departure_type = (row.get(type_col) or "").strip().lower()

            # Departure date
            departure_date = None
            if departure_col and row.get(departure_col):
                departure_date = _parse_datetime(row.get(departure_col))

            # Tenure: None when the file does not say. A written 0 is a known 0.
            tenure_months: int | None = None
            if tenure_col and row.get(tenure_col):
                try:
                    tenure_str = str(row.get(tenure_col)).replace(",", "").strip()
                    tenure_value = float(tenure_str)
                    if "year" in tenure_col.lower():
                        tenure_value *= 12
                    tenure_months = int(tenure_value) if tenure_value >= 0 else None
                except (ValueError, TypeError, OverflowError):
                    tenure_months = None

            # Replaced
            replaced = False
            if replaced_col and row.get(replaced_col):
                replaced_str = str(row.get(replaced_col)).strip().lower()
                replaced = replaced_str in ["yes", "true", "1", "replaced", "backfilled"]

            rows.append({
                "name": name,
                "level": level,
                "department": dept,
                "departure_date": departure_date,
                "departure_type": departure_type,
                "tenure_months": tenure_months,
                "reason": reason,
                "replaced": replaced,
            })
        except Exception:
            pass

    return rows


def _compute_attrition_metrics(departures: list[dict[str, Any]]) -> dict[str, Any]:
    """Pure calculation — no LLM."""

    total_departures = len(departures)

    # By level
    by_level = Counter(d["level"] for d in departures)

    # By department
    by_dept = Counter(d["department"] for d in departures)

    # Churn reasons
    reasons = Counter(d["reason"] for d in departures)
    top_reasons = reasons.most_common(3)

    # Tenure analysis, over the departures whose tenure is known. An unwritten one used to count as an early departure.
    tenures = [d["tenure_months"] for d in departures if d["tenure_months"] is not None]
    avg_tenure_months = int(sum(tenures) / len(tenures)) if tenures else None
    unknown_tenure_count = total_departures - len(tenures)

    # Early departures (< 6 months); no rate when nobody's tenure is known
    early_count = sum(1 for t in tenures if t < 6)
    early_departure_rate = round(early_count / len(tenures), 3) if tenures else None

    # Replaced rate
    replaced_count = len([d for d in departures if d["replaced"]])
    replaced_rate = replaced_count / total_departures if total_departures > 0 else 0

    # Recent departures (last 90 days — estimated)
    # Assuming data is recent; count last third as recent
    recent_threshold = max(1, total_departures // 3)
    recent_departures = departures[:recent_threshold]

    # Involuntary departures — either the `departure_type` column (documented
    # dropzone format) or the free-text reason says so.
    involuntary = [
        d for d in departures
        if d.get("departure_type") in INVOLUNTARY_MARKERS or d["reason"] in INVOLUNTARY_MARKERS
    ]
    involuntary_rate = len(involuntary) / total_departures if total_departures > 0 else 0

    # Not measured: a fixed amount per departure, said beside every place the total is shown.
    replacement_cost_estimate = total_departures * ASSUMED_REPLACEMENT_COST_TRY * 100

    return {
        "total_departures": total_departures,
        "by_level": dict(by_level),
        "by_department": dict(by_dept),
        "avg_tenure_months": avg_tenure_months,
        "early_departure_rate": early_departure_rate,
        "early_departures_count": early_count,
        "unknown_tenure_count": unknown_tenure_count,
        "replaced_rate": round(replaced_rate, 3),
        "replaced_count": replaced_count,
        "involuntary_rate": round(involuntary_rate, 3),
        "involuntary_departures_count": len(involuntary),
        "attrition_reasons": dict(top_reasons),
        "recent_departures_count": len(recent_departures),
        "estimated_replacement_cost": replacement_cost_estimate,
    }


def _build_attrition_alerts(metrics: dict[str, Any]) -> list[dict[str, str]]:
    """Generate alerts based on attrition metrics."""
    alerts = []

    # High early departure rate
    if (metrics.get("early_departure_rate") or 0) > 0.20:
        unknown = metrics.get("unknown_tenure_count") or 0
        note = f" ({unknown} with unknown tenure not counted)" if unknown else ""
        alerts.append({
            "level": "critical",
            "message": f"High early departures: {metrics['early_departure_rate']*100:.0f}% leave within 6 months{note} — investigate onboarding"
        })

    # Unbalanced replacement coverage
    if metrics.get("replaced_rate", 0) < 0.5 and metrics.get("total_departures", 0) > 5:
        alerts.append({
            "level": "warning",
            "message": f"Only {metrics['replaced_rate']*100:.0f}% of departures replaced — hiring gap detected"
        })

    # High involuntary departures
    if metrics.get("involuntary_rate", 0) > 0.15:
        alerts.append({
            "level": "warning",
            "message": f"High involuntary departures: {metrics['involuntary_rate']*100:.0f}% — review management & culture"
        })

    # High attrition cost
    cost = metrics.get("estimated_replacement_cost", 0)
    if cost > 1_000_000 * 100:  # > 1,000,000 lira
        alerts.append({
            "level": "warning",
            "message": f"Ayrılan çalışanların yerini doldurma maliyeti: {format_currency_try(cost)} "
                       f"({REPLACEMENT_COST_NOTE}). Çalışanı elde tutma programlarını değerlendirin."
        })

    return alerts


@labels_skipped_ai_step
async def _generate_attrition_narrative(
    metrics: dict[str, Any],
    settings,
    survival_result: dict[str, Any] | None = None,
) -> str:
    """Türkçe CHRO narrative — survival analysis bağlamıyla."""
    # Survival context
    survival_context = ""
    if survival_result and (survival_result.get("summary") or {}).get("annual_attrition_pct") is not None:
        s = survival_result["summary"]
        survival_context = (
            f"\nSurvival analizi: yıllık ayrılma %{s.get('annual_attrition_pct', 0):.0f}, "
            f"12 aylık tutunma %{s.get('survival_at_12m_pct', 0):.0f}, "
            f"kritik risk: {s.get('critical_risk_count', 0)} kişi"
        )
        if survival_result.get("high_risk_cohorts"):
            top = survival_result["high_risk_cohorts"][0]
            survival_context += (
                f", en riskli grup: '{top['department']}' / '{top['level']}'"
            )

    total       = metrics.get("total_departures", 0)
    tenure      = metrics.get("avg_tenure_months")
    early_rate  = metrics.get("early_departure_rate")
    unknown     = metrics.get("unknown_tenure_count") or 0
    unknown_said = f"{unknown} kişinin çalışma süresi bilinmiyor; erken ayrılma hesabına katılmadı." if unknown else ""
    tenure_said = "bilinmiyor" if tenure is None else f"{tenure:.0f} ay"
    involuntary = metrics.get("involuntary_departures_count", 0)

    try:
        from app.platform.model_gateway import complete_text

        return (await complete_text(
            task="short_narrative",
            system_prompt=(
                "Sen deneyimli bir CHRO'sun. İşten ayrılma verilerini ve survival analizini "
                "inceleyerek Türkçe kısa, eyleme dönüştürülebilir bir özet yaz.\n"
                "Yapı:\n"
                "1. Attrition durumunun 1-2 cümlelik özeti\n"
                "2. En kritik grup/dönem\n"
                "3. İK ekibinin hemen yapması gereken 2-3 somut eylem\n"
                "Rakamları Türkçe birimlerle kullan."
            ),
            prompt=(
                f"Toplam ayrılma: {total} | Ort. kıdem: {tenure_said} | "
                f"Erken ayrılma: {'bilinmiyor' if early_rate is None else f'%{early_rate*100:.0f}'}"
                + (f" | {unknown_said}" if unknown else "")
                + survival_context
            ),
            max_tokens=600,
        )).strip()
    except Exception:
        pass

    # Fallback rule-based narrative
    narrative_lines = [
        f"Toplam {total} işten ayrılma analiz edildi. Ortalama kıdem: {tenure_said}."
    ]

    if unknown:
        narrative_lines.append(unknown_said)

    if early_rate:
        narrative_lines.append(
            f"Erken ayrılma (<6 ay): ayrılmaların %{early_rate*100:.0f}'i."
        )

    if involuntary > 0:
        narrative_lines.append(
            f"Involuntary departures: {involuntary} terminations/layoffs."
        )

    return " ".join(narrative_lines)


async def run_attrition_agent(state: CHROState, config: dict) -> dict[str, Any]:
    """
    Attrition Skill Agent.
    done_when: state['attrition']['total_departures'] is an integer
    """

    result = {
        "attrition": None,
        "logs": state.get("logs") or [],
        "error": None,
    }

    try:
        csv_text = state.get("attrition_csv") or ""
        rows = _parse_attrition_csv(csv_text)
        metrics = _compute_attrition_metrics(rows)
        alerts  = _build_attrition_alerts(metrics)

        # ── Survival analysis ─────────────────────────────────────────────────
        survival_result: dict[str, Any] | None = None
        try:
            from app.agents.chro.survival import SurvivalAnalyzer

            # Current employees from headcount state (if available)
            current_employees = []
            hc = state.get("headcount") or {}
            if hc.get("employees"):
                current_employees = hc["employees"]

            if rows or current_employees:
                analyzer = SurvivalAnalyzer(
                    employees=current_employees,
                    departures=rows,
                )
                survival_result = analyzer.compute_full_analysis()
        except Exception as surv_exc:
            logger.warning("Survival analysis failed: %s", surv_exc)

        narrative = await _generate_attrition_narrative(
            metrics, config.get("settings"), survival_result=survival_result
        )

        result["attrition"] = {
            **metrics,
            "alerts":           alerts,
            "narrative":        narrative,
            "survival_analysis": survival_result,
        }

        log = CHROStepLog(
            node="attrition_agent",
            status="completed",
            message=f"Analyzed {len(rows)} departures",
            metrics={"total_departures": metrics["total_departures"]},
        )
        result["logs"].append(log)

    except Exception:
        logger.exception("İşten ayrılma adımı başarısız (job=%s)", state.get("job_id"))
        result["error"] = step_failed_message("İşten ayrılma")
        log = CHROStepLog(
            node="attrition_agent",
            status="failed",
            message=step_failed_message("İşten ayrılma"),
        )
        result["logs"].append(log)

    return result
