"""The one reader of the CTO score: technology risk from 0 (healthiest) to 1 (worst), or None.

The CTO pipeline scores 0-10 and counts problems. Another source once wrote its own scale (0-100, higher = better) into
the same field, so a number is read only when its record says which scale it is on. The scale is never guessed from the
size of the number: a score of unknown source is unknown, and enters no score.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SCALE_KEY = "score_scale"
CTO_SCALE = "risk_0_10"


def scale_of(summary: Mapping[str, Any] | None) -> str | None:
    """The scale of a summary's `overall_health_score`, or None when its source is unknown.

    A CTO analysis stored before the label is known by its `component_scores`: only the CTO pipeline writes them there.
    """
    summary = summary or {}
    if summary.get(SCALE_KEY) == CTO_SCALE or "component_scores" in summary:
        return CTO_SCALE
    return None


def risk_from(score: Any, scale: str | None) -> float | None:
    if scale != CTO_SCALE or isinstance(score, bool) or not isinstance(score, (int, float)):
        return None
    return max(0.0, min(1.0, float(score) / 10.0))


def tech_risk(summary: Mapping[str, Any] | None) -> float | None:
    """`summary` is a `cto_summary`, or a record that carries its score and scale (the CEO's `tech_summary`)."""
    return risk_from((summary or {}).get("overall_health_score"), scale_of(summary))


def tech_score(summary: Mapping[str, Any] | None) -> float | None:
    """The same score as it is shown, 0 (healthiest) to 10 (worst); None when its scale is unknown."""
    return None if summary is None or tech_risk(summary) is None else float(summary["overall_health_score"])
