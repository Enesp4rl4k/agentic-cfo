"""Preflight findings about the LLM token budget's own configuration (split out of `preflight.py`, which is at the
module-length ceiling): where its counters live, and whether its ceilings are ordered so demo guests cannot starve
real organisations. Pure, like every finding: logs nothing, raises nothing."""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from app.core.redis_client import redis_disabled

if TYPE_CHECKING:
    from app.config import Settings
    from app.core.preflight import Finding


def budget_findings(settings: Settings, env: Mapping[str, str]) -> list[Finding]:
    from app.core.preflight import _PRODUCTION_ENVS, _fatal, app_env

    out: list[Finding] = []
    if redis_disabled(env) and app_env(env) in _PRODUCTION_ENVS:
        out.append(_fatal("redis_disabled_in_production", (
            f"APP_ENV={app_env(env)} with DISABLE_REDIS=true: the LLM token budget and the rate limiter would count in each "
            "worker's memory, so two workers double every limit. Unset it and point REDIS_URL at the broker.")))
    pool, ceiling = settings.llm_budget_guest_pool_daily_tokens, settings.llm_budget_global_daily_tokens
    if pool >= ceiling:
        out.append(_fatal("llm_budget_guest_pool_not_below_global", (
            f"LLM_BUDGET_GUEST_POOL_DAILY_TOKENS={pool} is not below LLM_BUDGET_GLOBAL_DAILY_TOKENS={ceiling}: all demo guests "
            "together could use the whole day's capacity and switch the AI off for real organisations. Keep the guest pool "
            "well under the global ceiling (docs/ops/configuration.md).")))
    return out
