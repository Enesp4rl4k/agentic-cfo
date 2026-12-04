"""A mistyped BUSINESS_TIMEZONE is a configuration error, never a default (PR #168 review).

Two places must say so: the production preflight refuses it at start (FATAL `invalid_business_timezone`), and
the quota meter raises instead of reading "0 used" (a company at its limit would otherwise upload without bound).
"""
from __future__ import annotations

import uuid

import pytest

from app.core import clock
from app.core.preflight import FATAL, check_settings
from app.services.usage_meter import (
    PLAN_LIMITS,
    UsageLimitExceeded,
    check_upload_limit,
    get_monthly_usage,
)
from tests.test_preflight import CLEAN_ENV, production_settings
from tests.test_usage_meter import maker, seed  # noqa: F401  (the `maker` fixture)

CODE = "invalid_business_timezone"


def _fatal_codes(env: dict[str, str]) -> set[str]:
    return {f.code for f in check_settings(production_settings(), env) if f.severity == FATAL}


def test_an_unknown_business_timezone_is_fatal_at_start() -> None:
    assert CODE in _fatal_codes({**CLEAN_ENV, "BUSINESS_TIMEZONE": "Mars/Olympus"})


def test_a_known_business_timezone_is_not_a_finding() -> None:
    assert CODE not in _fatal_codes({**CLEAN_ENV, "BUSINESS_TIMEZONE": "Europe/Berlin"})


@pytest.mark.parametrize("value", [None, "", "   "], ids=["unset", "empty", "blank"])
def test_unset_or_empty_means_the_default_and_is_not_a_finding(value: str | None) -> None:
    env = dict(CLEAN_ENV)
    if value is not None:
        env["BUSINESS_TIMEZONE"] = value
    assert CODE not in _fatal_codes(env)


def test_the_default_name_itself_is_not_a_finding() -> None:
    assert CODE not in _fatal_codes({**CLEAN_ENV, "BUSINESS_TIMEZONE": clock.DEFAULT_BUSINESS_TZ})


async def test_an_invalid_timezone_makes_the_usage_count_raise_not_return_zero(maker, monkeypatch) -> None:  # noqa: F811
    org = str(uuid.uuid4())
    await seed(maker, org, n=3)
    async with maker() as s:
        assert await get_monthly_usage(org, "upload", s) == 3  # control: a valid zone counts
    monkeypatch.setenv("BUSINESS_TIMEZONE", "Mars/Olympus")
    async with maker() as s:
        with pytest.raises(ValueError):
            await get_monthly_usage(org, "upload", s)


async def test_an_org_at_its_limit_is_not_granted_an_upload_when_the_timezone_is_invalid(maker, monkeypatch) -> None:  # noqa: F811
    org = str(uuid.uuid4())
    limit = PLAN_LIMITS["free"]["uploads_per_month"]
    await seed(maker, org, n=limit)
    async with maker() as s:
        with pytest.raises(UsageLimitExceeded):  # control: with a valid zone the limit refuses
            await check_upload_limit(org, s)
    monkeypatch.setenv("BUSINESS_TIMEZONE", "Mars/Olympus")
    async with maker() as s:
        with pytest.raises(ValueError):  # a config error: not a grant (None) and not a quota refusal either
            await check_upload_limit(org, s)
