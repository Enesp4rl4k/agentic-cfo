"""Deterministic Decision Brief builder from semantic snapshot."""
from __future__ import annotations

from typing import Any

from app.services.runway import level_for_months
from app.services.semantic.catalog import HEALTH_WEIGHTS
from app.services.semantic.types import (
    BriefFinding,
    BriefOption,
    BriefRecommendation,
    CompanySemanticSnapshot,
    DecisionBrief,
)
from app.services.tech_risk import risk_from

CONFIDENCE_GATE = 0.80



# What a person reads for a conflict's machine names (a customer never sees `revenue_vs_canonical_inflow`).
_TOPIC_TR = {
    "revenue_vs_canonical_inflow": "gelir ile tahsil edilen para",
    "growth_vs_cash": "büyüme harcaması ile nakit ömrü",
    "cash_risk": "nakit riski",
    "revenue_outlook": "gelir görünümü",
}
_PARTY_TR = {"canonical": "defter"}


def _conflict_topic(raw: object, tr: bool) -> str:
    key = str(raw or "").strip()
    if not tr:
        return key or "cross-domain topic"
    return _TOPIC_TR.get(key, "iki rakam arasındaki fark")


def _conflict_party(raw: object, tr: bool) -> str:
    key = str(raw or "").strip()
    if not key:
        return "?"
    if tr and key in _PARTY_TR:
        return _PARTY_TR[key]
    return key.upper() if len(key) <= 5 else key

def _is_turkish(locale: str | None) -> bool:
    """Brief copy follows the org locale (snapshot carries org.locale at rebuild)."""
    return (locale or "").lower().startswith("tr")


def _months(value: float, tr: bool) -> str:
    """The runway as the radar prints it: one decimal, a comma in Turkish."""
    text = f"{value:.1f}"
    return text.replace(".", ",") if tr else text


def _num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# What "measured" means for the score. The score is a statement about how long the company's cash lasts and how it
# is doing, so it needs the one figure that says how long: a runway. The projector hands a runway on only when it
# is KNOWN (a proven bank balance and a burn over complete months, see `runway_for_display`), so a runway present
# here already covers months, not a day. A net margin alone never carries a score: it says how the period went, not
# how long the money lasts (a one-day statement used to lift 28/100 to 76/100 "stable" while the weekly view said
# the runway was unknown). The margin joins the weighting only where the projector measured it over a month or more
# of dated rows (`PNL_MIN_DAYS`). Every figure used must also clear the brief's confidence gate. `finance.critical_anomalies`
# is "0" whenever no anomaly was found, which is also what an unmeasured company looks like: it proves nothing.
_REQUIRED_FOR_SCORE = "finance.runway_months"
_MEASURED_FINANCE = (_REQUIRED_FOR_SCORE, "finance.net_margin")


def _is_measured(m: Any) -> bool:
    return m is not None and m.value is not None and float(m.confidence) >= CONFIDENCE_GATE


def compute_health_score(snapshot: CompanySemanticSnapshot) -> tuple[int | None, float]:
    """Weighted health 0–100, or None when the runway was not measured. Returns (score, min_confidence_among_used)."""
    mmap = snapshot.metric_map()
    if not _is_measured(mmap.get(_REQUIRED_FOR_SCORE)):
        return None, 0.0
    total_w = 0.0
    acc = 0.0
    min_conf = 1.0
    used = 0

    for mid, weight in HEALTH_WEIGHTS.items():
        m = mmap.get(mid)
        if not m or m.value is None:
            continue
        if mid in _MEASURED_FINANCE and not _is_measured(m):
            continue
        technology = risk_from(m.value, m.scale) if mid == "tech.health_score" else None
        if mid == "tech.health_score" and technology is None:
            continue  # no number, or one of unknown source: it enters neither the sum nor the weights
        used += 1
        min_conf = min(min_conf, float(m.confidence))
        val = m.value
        if mid == "finance.runway_months":
            n = _num(val)
            contrib = 0.0 if n is None else min(max(n / 18.0, 0.0), 1.0)
        elif mid == "finance.net_margin":
            n = _num(val)
            contrib = 0.0 if n is None else min(max((n + 0.1) / 0.4, 0.0), 1.0)
        elif mid == "finance.critical_anomalies":
            n = _num(val) or 0.0
            contrib = 1.0 if n <= 0 else max(0.0, 1.0 - n * 0.25)
        elif mid == "growth.overall_roas":
            n = _num(val)
            contrib = 0.0 if n is None else min(max(n / 3.0, 0.0), 1.0)
        elif technology is not None:
            contrib = 1.0 - technology
        elif mid == "people.attrition_rate":
            n = _num(val)
            if n is None:
                contrib = 0.5
            else:
                contrib = max(0.0, 1.0 - (n if n <= 1 else n / 100.0) / 0.3)
        elif mid == "risk.overall_score":
            n = _num(val)
            if n is None:
                contrib = 0.5
            elif n <= 10:
                contrib = 1.0 - (n / 10.0)
            else:
                contrib = 1.0 - min(n / 100.0, 1.0)
        else:
            contrib = 0.5
        acc += weight * contrib
        total_w += weight

    if total_w <= 0 or used == 0:
        return None, 0.0
    score = round(100 * (acc / total_w))
    return max(0, min(100, score)), min_conf


# The figures an alert or a score can rest on: how long the cash lasts and what the period earned. A day's revenue or a
# count of anomalies that is "0" because nothing was looked for is not one of them.
_ALERT_METRICS = (_REQUIRED_FOR_SCORE, "finance.net_margin", "finance.gross_margin")


def nothing_measured(snapshot: CompanySemanticSnapshot) -> bool:
    """True when neither the cash runway nor a margin was measured: "no alert" would be a claim about nothing."""
    mmap = snapshot.metric_map()
    return not any(_is_measured(mmap.get(mid)) for mid in _ALERT_METRICS)


def build_from_snapshot(
    snapshot: CompanySemanticSnapshot,
    *,
    conflicts: list[dict[str, Any]] | None = None,
) -> DecisionBrief:
    values = snapshot.values()
    mmap = snapshot.metric_map()
    health, _min_conf = compute_health_score(snapshot)
    tr = _is_turkish(snapshot.locale)
    blank = nothing_measured(snapshot)
    findings: list[BriefFinding] = []

    runway = _num(values.get("finance.runway_months"))
    # The snapshot carries a runway only when it is KNOWN; the class is the service's.
    runway_level = level_for_months(runway, proven=True)
    if runway_level and runway is not None:
        findings.append(
            BriefFinding(
                severity="critical" if runway_level == "critical" else "high",
                domain="finance",
                statement=(
                    f"Nakit koşu süresi {_months(runway, tr)} ay — 6 aylık güvenlik eşiğinin altında."
                    if tr
                    else f"Cash runway is {_months(runway, tr)} months — below the 6-month safety threshold."
                ),
                metric_ids=["finance.runway_months"],
                evidence_refs=list(mmap["finance.runway_months"].evidence_refs)
                if "finance.runway_months" in mmap
                else [],
                confidence=float(mmap["finance.runway_months"].confidence)
                if "finance.runway_months" in mmap
                else 0.85,
            )
        )

    crit = _num(values.get("finance.critical_anomalies")) or 0
    if crit > 0:
        findings.append(
            BriefFinding(
                severity="high",
                domain="finance",
                statement=(
                    f"{int(crit)} kritik finansal anormallik incelenmeli."
                    if tr
                    else f"{int(crit)} critical financial anomalies require review."
                ),
                metric_ids=["finance.critical_anomalies"],
                confidence=1.0,
            )
        )

    roas = _num(values.get("growth.overall_roas"))
    if roas is not None and roas < 1.5:
        findings.append(
            BriefFinding(
                severity="medium",
                domain="growth",
                statement=(
                    f"Birleşik ROAS {roas:.2f}x — pazarlama verimliliği baskı altında."
                    if tr
                    else f"Blended ROAS is {roas:.2f}x — marketing efficiency is under pressure."
                ),
                metric_ids=["growth.overall_roas"],
                confidence=float(mmap["growth.overall_roas"].confidence)
                if "growth.overall_roas" in mmap
                else 0.8,
            )
        )

    attrition = _num(values.get("people.attrition_rate"))
    if attrition is not None:
        rate = attrition if attrition <= 1 else attrition / 100.0
        if rate > 0.2:
            findings.append(
                BriefFinding(
                    severity="high",
                    domain="people",
                    statement=(
                        f"Yıllık kayıp oranı ~%{rate * 100:.0f} — elde tutma riski yüksek."
                        if tr
                        else f"Annualized attrition ~{rate * 100:.0f}% — retention risk elevated."
                    ),
                    metric_ids=["people.attrition_rate"],
                    confidence=float(mmap["people.attrition_rate"].confidence)
                    if "people.attrition_rate" in mmap
                    else 0.8,
                )
            )

    risk_score = _num(values.get("risk.overall_score"))
    if risk_score is not None and ((risk_score <= 10 and risk_score >= 7) or risk_score >= 70):
        findings.append(
            BriefFinding(
                severity="high",
                domain="risk",
                statement=(
                    "Kurumsal risk skoru yüksek."
                    if tr
                    else "Enterprise risk score is elevated."
                ),
                metric_ids=["risk.overall_score"],
                confidence=float(mmap["risk.overall_score"].confidence)
                if "risk.overall_score" in mmap
                else 0.8,
            )
        )

    for conflict in conflicts or []:
        topic = _conflict_topic(conflict.get("topic"), tr)
        agent_a = _conflict_party(conflict.get("agent_a"), tr)
        agent_b = _conflict_party(conflict.get("agent_b"), tr)
        findings.append(
            BriefFinding(
                severity="high",
                domain="governance",
                statement=(
                    f"İki kaynak birbirini tutmuyor: {topic} ({agent_a} ile {agent_b})."
                    if tr
                    else f"Open agent conflict on {topic} ({agent_a} vs {agent_b})."
                ),
                metric_ids=[],
                confidence=float(conflict.get("consensus_score") or 0.75),
            )
        )

    if not findings:
        # "No alert" is a statement about figures that were looked at. With none measured it would be a reassurance
        # the evidence does not carry: say that nothing was measured, with no confidence of its own.
        findings.append(
            BriefFinding(
                severity="info",
                domain="general",
                statement=(
                    ("Nakit ömrü ve kâr marjı ölçülemedi; bir uyarı olup olmadığı söylenemiyor." if tr
                     else "Neither the cash runway nor a margin could be measured; whether anything needs attention cannot be said.")
                    if blank
                    else ("Bu dönem için dikkat çeken bir uyarı yok." if tr else "No alerts stand out for this period.")
                ),
                metric_ids=[],
                confidence=1.0 if blank else 0.9,
            )
        )

    # An option exists only where THIS company's own figures give a reason for it, and it says that figure. No
    # fixed advice and no fixed threshold of ours is presented as the customer's fact: with no basis, no option.
    options: list[BriefOption] = []
    rec_idx: int | None = None
    if runway_level and runway is not None:
        months = _months(runway, tr)
        rec_idx = 0
        options.append(
            BriefOption(
                title="Nakit koşusunun korunması" if tr else "Protecting runway",
                impact_summary=(
                    f"Nakit koşu süresi {months} ay. Kritik olmayan giderlerin ertelenmesi ve tahsilatların hızlanması bu süreyi uzatır."
                    if tr
                    else f"Cash runway is {months} months. Deferring non-critical opex and speeding up collections lengthens it."
                ),
                linked_cf_action="cost_cut",
            )
        )
        options.append(
            BriefOption(
                title="Yeni işe alımın zamanlaması" if tr else "Timing of new hires",
                impact_summary=(
                    f"Nakit koşu süresi {months} ay; yeni kadro aylık çıkışı artırır ve bu süreyi kısaltır."
                    if tr
                    else f"Cash runway is {months} months; new headcount raises monthly outflow and shortens it."
                ),
                linked_cf_action="headcount_change",
            )
        )
    if roas is not None and roas < 1.5:
        if rec_idx is None:
            rec_idx = len(options)
        options.append(
            BriefOption(
                title="Büyüme bütçesinin dağılımı" if tr else "Growth spend allocation",
                impact_summary=(
                    f"Birleşik ROAS {roas:.2f}x; getirisi düşük kanallar bu oranı aşağı çeker."
                    if tr
                    else f"Blended ROAS is {roas:.2f}x; low-ROAS channels pull it down."
                ),
                linked_cf_action="marketing_invest",
            )
        )

    finding_confs = [f.confidence for f in findings]
    min_finding_conf = min(finding_confs) if finding_confs else 1.0
    awaiting = min_finding_conf < CONFIDENCE_GATE
    if any(f.severity == "critical" for f in findings):
        awaiting = True

    if health is None and blank:
        headline = (
            "Nakit ömrü ve kâr marjı ölçülemedi; şirket sağlığı için puan verilmiyor."
            if tr
            else "Neither the cash runway nor a margin could be measured; no health score is given."
        )
    elif health is None:
        headline = (
            "Nakit ömrü ölçülemedi; şirket sağlığı için puan verilmiyor."
            if tr
            else "The cash runway could not be measured; no health score is given."
        )
    elif health >= 75:
        headline = (
            f"Şirket sağlığı {health}/100 — {snapshot.period.key} için istikrarlı seyir."
            if tr
            else f"Company health {health}/100 — stable trajectory for {snapshot.period.key}."
        )
    elif health >= 50:
        headline = (
            f"Şirket sağlığı {health}/100 — karmaşık sinyaller; nakit ve büyüme verimliliği öne çıkıyor."
            if tr
            else f"Company health {health}/100 — mixed signals; cash and growth efficiency stand out."
        )
    else:
        headline = (
            f"Şirket sağlığı {health}/100 — yüksek risk sinyalleri var."
            if tr
            else f"Company health {health}/100 — elevated risk signals."
        )

    return DecisionBrief(
        period=snapshot.period.key,
        currency=snapshot.currency,
        locale=snapshot.locale,
        headline=headline,
        health_score=health,
        findings=findings,
        options=options,
        recommendation=(
            BriefRecommendation(
                title=options[rec_idx].title,
                rationale=options[rec_idx].impact_summary,
                option_index=rec_idx,
            )
            if rec_idx is not None
            else None
        ),
        conflicts=list(conflicts or []),
        awaiting_review=awaiting,
        nothing_measured=blank,
    )


def enrich_brief_from_ceo_synthesis(
    brief: DecisionBrief,
    ceo_result: dict[str, Any] | None,
) -> DecisionBrief:
    """Map CEO synthesis narrative into options/findings without inventing numbers."""
    if not ceo_result:
        return brief
    priorities = ceo_result.get("strategic_priorities") or []
    if isinstance(priorities, list) and priorities:
        for p in priorities[:3]:
            if isinstance(p, dict):
                title = str(p.get("title") or p.get("priority") or "Strategic priority")
                impact = str(p.get("rationale") or p.get("description") or "")
                brief.options.append(
                    BriefOption(title=title, impact_summary=impact[:280], linked_cf_action=None)
                )
    cross = ceo_result.get("cross_risks") or []
    if isinstance(cross, list):
        for r in cross[:5]:
            if not isinstance(r, dict):
                continue
            sev = str(r.get("severity") or "medium")
            if sev not in {"critical", "high", "medium", "low", "info"}:
                sev = "medium"
            brief.findings.append(
                BriefFinding(
                    severity=sev,  # type: ignore[arg-type]
                    domain=str(r.get("domain") or "ceo"),
                    statement=str(r.get("description") or r.get("title") or "Cross-domain risk"),
                    metric_ids=[],
                    confidence=float(r.get("confidence") or 0.75),
                )
            )
    if any(f.confidence < CONFIDENCE_GATE for f in brief.findings):
        brief.awaiting_review = True
    return brief
