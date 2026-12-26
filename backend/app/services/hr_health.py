"""The one reader of the people score: health from 0 (worst) to 10 (healthiest), or None.

`chro_health_score` was stored as a risk (10 = worst) until 2026-10-10 and as a health (10 = best) since, under one
name. A record is read only when it shows it is of the second kind; the direction is never guessed from the size of the
number, and a score of unknown direction is not turned round: it is missing.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.services.tech_risk import SCALE_KEY

HR_SCALE = "health_0_10"


def _section(chro: Mapping[str, Any] | None, key: str) -> Mapping[str, Any]:
    value = (chro or {}).get(key)
    return value if isinstance(value, Mapping) else {}


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def scale_of(chro: Mapping[str, Any] | None) -> str | None:
    """The scale of a CHRO result's score, or None when it is unknown.

    A result stored before the label is known by `headcount.total_fte`: the change that turned the score into a health
    (87cd3170) also added that field, and nothing wrote it before.
    """
    summary = _section(chro, "chro_summary")
    if SCALE_KEY in summary:
        return HR_SCALE if summary[SCALE_KEY] == HR_SCALE else None
    return HR_SCALE if _num(_section(chro, "headcount").get("total_fte")) is not None else None


def hr_health(chro: Mapping[str, Any] | None) -> float | None:
    """`chro` is the whole CHRO result, not its summary: an unlabelled score is recognised by the headcount section."""
    return _num(_section(chro, "chro_summary").get("chro_health_score")) if scale_of(chro) == HR_SCALE else None
