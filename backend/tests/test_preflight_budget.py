"""Preflight rules about the LLM token budget's configuration: the guest pool stays under the global ceiling, and
DISABLE_REDIS is read one way by the preflight and the Redis client."""
from __future__ import annotations

import pytest

from app.config import Settings
from app.core.preflight import FATAL, PreflightError, check_settings, enforce
from app.core.redis_client import redis_disabled, redis_enabled
from tests.test_preflight import CLEAN_ENV, codes, production_settings

CODE = "llm_budget_guest_pool_not_below_global"


def test_the_shipped_defaults_keep_the_guest_pool_under_the_global_ceiling() -> None:
    assert CODE not in codes(check_settings(production_settings(), CLEAN_ENV))


@pytest.mark.parametrize(("pool", "ceiling"), [(5_000_000, 5_000_000), (6_000_000, 5_000_000), (1, 1)])
def test_a_guest_pool_at_or_above_the_global_ceiling_is_refused_at_start(pool: int, ceiling: int) -> None:
    s = production_settings(llm_budget_guest_pool_daily_tokens=pool, llm_budget_global_daily_tokens=ceiling)
    assert CODE in codes(check_settings(s, CLEAN_ENV), FATAL)
    with pytest.raises(PreflightError, match=CODE):
        enforce(s, CLEAN_ENV)


def test_a_guest_pool_just_under_the_ceiling_passes_and_outside_production_it_only_warns() -> None:
    ok = production_settings(llm_budget_guest_pool_daily_tokens=4_999_999)
    assert CODE not in codes(check_settings(ok, CLEAN_ENV))
    bad = Settings(_env_file=None, use_sqlite=True, llm_budget_guest_pool_daily_tokens=9, llm_budget_global_daily_tokens=9)
    assert CODE in codes(enforce(bad, {"APP_ENV": "development"}))      # logged, not raised: development is not blocked


@pytest.mark.parametrize("value", ["true", "TRUE", "True", " true ", "false", "FALSE", "", "1", "yes"])
def test_the_preflight_and_the_redis_client_read_disable_redis_the_same_way(monkeypatch, value: str) -> None:
    monkeypatch.setenv("DISABLE_REDIS", value)
    monkeypatch.delenv("USE_SQLITE", raising=False)
    flagged = "redis_disabled_in_production" in codes(check_settings(production_settings(), {**CLEAN_ENV, "DISABLE_REDIS": value}))
    assert flagged == redis_disabled() == (not redis_enabled()) == (value.strip().lower() == "true")
