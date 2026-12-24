"""OKR scoring: progress, status, momentum, confidence and the averages. Pure functions, no I/O and no model."""
from __future__ import annotations

from typing import Any

# A key result, or an objective, nobody measured: neither a success nor a failure.
NOT_MEASURED = "not_measured"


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


def _score_text(score: float | None) -> str:
    return "Veri yok" if score is None else f"{score:.0%}"
