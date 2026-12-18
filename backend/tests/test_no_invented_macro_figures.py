"""No macro figure is ever invented (pilot rehearsal 6, finding 3).

/analytics showed USD/TRY 32.50, EUR/TRY 35.20, policy rate 45 %, inflation 65 % and "01.01.2024" as if they were
today's market: the service filled every missing series from a fixed table. A figure the source did not give is
empty ("veri yok"); nothing stands in its place.
"""
from __future__ import annotations

import pathlib
import re

import pytest

from app.services.tcmb_macro import (
    UNAVAILABLE,
    MacroSnapshot,
    TCMBMacroService,
    get_macro_context_for_agents,
)

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
FIGURES = ("usd_try", "eur_try", "policy_rate_pct", "inflation_pct", "ppi_pct", "repo_rate_pct")


async def _no_cached(self=None):
    return None


async def _no_save(self=None, snapshot=None):
    return None


async def test_without_a_source_every_figure_is_empty(monkeypatch):
    # "No source" means no key AND nothing cached: a snapshot another test (or an earlier run) left in Redis is a source.
    monkeypatch.setattr(TCMBMacroService, "_try_redis_cache", _no_cached)
    snap = await TCMBMacroService(api_key="").get_macro_snapshot()
    assert snap.data_source == UNAVAILABLE and snap.as_of is None
    assert all(getattr(snap, k) is None for k in FIGURES)
    assert snap.real_cost_of_capital() is None
    assert "inflation_adjusted_growth_example" not in snap.to_dict()


async def test_a_series_the_api_did_not_give_stays_empty(monkeypatch):
    svc = TCMBMacroService(api_key="k")

    async def fetch(code: str) -> float | None:
        return 31.0 if code == "TP.DK.USD.A" else None

    monkeypatch.setattr(svc, "_fetch_series", fetch)
    monkeypatch.setattr(TCMBMacroService, "_save_redis_cache", _no_save)   # a test's made-up rate never reaches a shared cache
    snap = await svc.get_macro_snapshot(force_refresh=True)
    assert snap.usd_try == 31.0 and snap.data_source == "tcmb_api"
    assert snap.eur_try is None and snap.inflation_pct is None and snap.policy_rate_pct is None
    assert snap.real_cost_of_capital() is None


async def test_no_key_gives_no_exchange_rate_trend():
    assert await TCMBMacroService(api_key="").get_exchange_rate_trend("USD", 30) == []


async def test_the_agents_are_told_the_figures_are_missing_not_given_old_ones(monkeypatch):
    async def none(self, force_refresh: bool = False) -> MacroSnapshot:
        return MacroSnapshot.unavailable()

    monkeypatch.setattr(TCMBMacroService, "get_macro_snapshot", none)
    ctx = await get_macro_context_for_agents()
    assert "USD/TRY: veri yok" in ctx["agent_prompt_addition"] and "%65" not in ctx["agent_prompt_addition"]
    assert ctx["macro_context"]["usd_try"] is None


def test_no_macro_figure_is_a_literal_in_the_backend():
    pattern = re.compile(r"""["']?(usd_try|eur_try|policy_rate_pct|inflation_pct|ppi_pct|repo_rate_pct)["']?\s*[:=]\s*-?\d""")
    found = [f"{p.relative_to(APP)}:{n} {line.strip()[:80]}"
             for p in APP.rglob("*.py") for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
             if pattern.search(line)]
    assert not found, "a macro figure must come from a source, never from a literal:\n  " + "\n  ".join(found)


@pytest.mark.parametrize("old", ["32.5", "35.2", "static_fallback"])
def test_the_old_fixed_table_is_gone(old):
    text = (APP / "services" / "tcmb_macro.py").read_text(encoding="utf-8")
    assert old not in text
