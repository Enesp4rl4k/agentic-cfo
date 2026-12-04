"""An unreadable erasure tombstone refuses the write: "unknown" is never read as "not erased".

`org_erased_now` (a session of its own, for Redis writers) used to log a WARNING and answer False when the database
could not say, so a company being erased kept receiving writes while the tombstone was unreadable. It now raises
`TombstoneUnreadableError` (distinct from `OrgErasedError`, which says the company IS erased) and
`redis_write_allowed` answers False. The normal path is untouched.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import OperationalError

from app.core import degraded
from app.services.privacy import tombstone


@pytest.fixture(autouse=True)
def _fresh():
    degraded.reset()
    tombstone._ERASED_SEEN.clear()
    tombstone._LIVE_SEEN.clear()
    yield
    tombstone._ERASED_SEEN.clear()
    tombstone._LIVE_SEEN.clear()
    degraded.reset()


async def _unreadable(db, org_id):
    raise OperationalError("SELECT", {}, Exception("connection lost"))


async def test_an_unreadable_tombstone_is_an_explicit_error_not_not_erased(monkeypatch):
    monkeypatch.setattr(tombstone, "is_erased", _unreadable)
    with pytest.raises(tombstone.TombstoneUnreadableError):
        await tombstone.org_erased_now(str(uuid.uuid4()))
    assert not issubclass(tombstone.TombstoneUnreadableError, tombstone.OrgErasedError)  # "unknown", not "erased"
    assert degraded.counts() == {"tombstone.unreadable": 1}


async def test_a_programming_error_while_reading_the_tombstone_also_refuses(monkeypatch):
    async def bug(db, org_id):
        raise TypeError("bug")

    monkeypatch.setattr(tombstone, "is_erased", bug)
    with pytest.raises(tombstone.TombstoneUnreadableError):
        await tombstone.org_erased_now(str(uuid.uuid4()))


async def test_a_redis_write_is_refused_while_the_tombstone_is_unreadable_and_asked_again_after(monkeypatch):
    org = str(uuid.uuid4())
    monkeypatch.setattr(tombstone, "is_erased", _unreadable)
    assert await tombstone.redis_write_allowed(org) is False
    assert org not in tombstone._LIVE_SEEN  # not remembered as live: the next write asks again

    async def live(db, org_id):
        return False

    monkeypatch.setattr(tombstone, "is_erased", live)
    assert await tombstone.redis_write_allowed(org) is True  # the normal path is unaffected


async def test_an_erased_organisation_is_still_refused_and_a_live_one_allowed(monkeypatch):
    erased, live = str(uuid.uuid4()), str(uuid.uuid4())

    async def answer(db, org_id):
        return org_id == erased

    monkeypatch.setattr(tombstone, "is_erased", answer)
    assert await tombstone.redis_write_allowed(erased) is False
    assert await tombstone.redis_write_allowed(live) is True
    assert await tombstone.org_erased_now(None) is False
