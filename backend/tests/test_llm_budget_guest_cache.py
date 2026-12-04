"""The guest lookup cache of the LLM budget (`llm_budget._is_guest`) is bounded, and a failed lookup still means guest."""
from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

import app.database as database
from app.platform import llm_budget as budget


class _FakeDb:
    def __init__(self, rows: dict[str, bool], calls: list[str], fail: bool) -> None:
        self.rows, self.calls, self.fail = rows, calls, fail

    async def __aenter__(self) -> _FakeDb:
        return self

    async def __aexit__(self, *_a: object) -> None:
        return None

    async def get(self, _model: object, org: str) -> SimpleNamespace | None:
        self.calls.append(org)
        if self.fail:
            raise ConnectionError("database down")
        return None if org not in self.rows else SimpleNamespace(is_demo_guest=self.rows[org])


@pytest.fixture
def lookups(monkeypatch):
    budget.reset_for_tests()
    state = SimpleNamespace(rows={}, calls=[], fail=False)
    monkeypatch.setattr(database, "session_factory", lambda: lambda: _FakeDb(state.rows, state.calls, state.fail))
    yield state
    budget.reset_for_tests()


async def test_the_guest_cache_is_bounded_and_drops_the_least_recently_used(monkeypatch, lookups) -> None:
    monkeypatch.setattr(budget, "_GUEST_MAX", 3)
    lookups.rows.update({f"org-{i}": i % 2 == 0 for i in range(10)})
    for i in range(3):
        assert await budget._is_guest(f"org-{i}") is (i % 2 == 0)
    assert await budget._is_guest("org-0") is True            # org-0 is used again: org-1 is now the oldest
    assert await budget._is_guest("org-3") is False           # a fourth org pushes the oldest out
    assert list(budget._GUEST) == ["org-2", "org-0", "org-3"] and len(budget._GUEST) == 3
    for i in range(4, 10):
        await budget._is_guest(f"org-{i}")
    assert len(budget._GUEST) == 3                            # however many orgs pass through
    lookups.calls.clear()
    assert await budget._is_guest("org-1") is False           # an evicted org is looked up again, with the right answer
    assert lookups.calls == ["org-1"]


async def test_a_failed_guest_lookup_is_still_a_guest_is_logged_and_is_not_cached(lookups, caplog) -> None:
    lookups.fail = True
    with caplog.at_level(logging.WARNING, logger=budget.logger.name):
        assert await budget._is_guest("org-down") is True
    assert "guest lookup failed" in caplog.text and "org-down" not in budget._GUEST
    lookups.fail, lookups.rows["org-down"] = False, False     # once the database is back the real answer is used
    assert await budget._is_guest("org-down") is False
