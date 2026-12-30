"""When a sprint velocity trend is known, and how the unified report words it."""
from __future__ import annotations

from typing import Any

MIN_TREND_SPRINTS = 6  # a third against a third: fewer than two sprints each says nothing

_WORDS = {"up": "Artıyor", "flat": "Yatay", "down": "Düşüyor"}


def too_few_sprints(velocity: dict[str, Any]) -> bool:
    count = velocity.get("sprints_analyzed")
    return count is not None and count < MIN_TREND_SPRINTS


def known_trend(velocity: dict[str, Any]) -> str | None:
    """None = not computed, not "flat"; a result stored with fewer sprints than a trend needs says "flat"."""
    return None if too_few_sprints(velocity) else velocity.get("velocity_trend")


def trend_text(velocity: dict[str, Any]) -> str:
    if velocity and too_few_sprints(velocity):
        return f"Yeterli sprint yok ({velocity['sprints_analyzed']}/{MIN_TREND_SPRINTS})"
    return _WORDS.get(known_trend(velocity) or "", "—")
