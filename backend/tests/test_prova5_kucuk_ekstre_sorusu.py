"""Pilot provası 5, bulgu 9a: ayrı Borç/Alacak sütunlu küçük ekstre, bakiyesi tek adımla bile tutuyorsa yön sorusu sormaz.

Borç/Alacak sözcüklerinin yönü bankaya göre değişir. Bakiye zinciri iki okumadan yalnız birini tutuyorsa (tek ayırt edici adım
yetse) dosyanın kendisi cevabı söyler. Bakiye sütunu yoksa kanıt yoktur: soru sorulur. Zincir her iki okumayı da tutuyorsa
("ambiguous") yine sorulur.
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.canonical_transaction import CanonicalTransaction
from tests import test_acik_kalem_yon_sorusu as T
from tests.test_acik_kalem_yon_sorusu import env, hazir  # noqa: F401
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401

pytestmark = pytest.mark.real_currency
KLASOR = T.KLASOR.parent / "ekstre_kucuk"


@pytest.fixture(autouse=True)
def _klasor(monkeypatch):
    monkeypatch.setattr(T, "KLASOR", KLASOR)


@pytest.mark.asyncio
@pytest.mark.parametrize("ad", ["iki_satir_bakiyeli.csv", "ayni_gun_iki_satir_bakiyeli.csv"])
async def test_a_small_statement_whose_balance_settles_the_convention_asks_nothing(env, monkeypatch, ad):  # noqa: F811
    client, _ = env
    _h, org_id, _job, soru = await hazir(env, monkeypatch, ad, "kucuk")
    assert soru is None, soru
    async with client._maker() as db:
        defter = list((await db.execute(select(CanonicalTransaction).where(CanonicalTransaction.org_id == org_id))).scalars())
    assert defter, "rows were read"
    gelen = [c for c in defter if c.direction == "income"]
    assert gelen and all("Gelen" in (c.description or "") for c in gelen)       # the direction is the bank's, not a guess
    assert all("Giden" not in (c.description or "") for c in gelen)


@pytest.mark.asyncio
async def test_a_statement_with_no_balance_column_still_asks(env, monkeypatch):  # noqa: F811
    _h, _org, _job, soru = await hazir(env, monkeypatch, "bakiyesiz.csv", "kucuk")
    assert soru is not None and soru["reason"] == "convention_unverified"
