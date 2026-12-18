"""Pilot provası 5, bulgu 9b: başlığı yönü kanıtlayan açık fatura listesi "kim kime ödeyecek" diye sormaz.

"Müşteri" sütunlu liste alacaktır: dosyanın kendisi söylüyor. Başlığı yön söylemeyen ("Cari", "Firma") ve
"Tedarikçi" listesi hâlâ sorar (nedeni aşağıda).
"""
from __future__ import annotations

import pytest

from tests import test_acik_kalem_yon_sorusu as T
from tests.test_acik_kalem_yon_sorusu import env, hazir, kalemler  # noqa: F401
from tests.test_ingest_no_silent_defaults import ortam  # noqa: F401

pytestmark = pytest.mark.real_currency
KLASOR = T.KLASOR.parent / "acik_kalem_baslik"


@pytest.fixture(autouse=True)
def _baslik_klasoru(monkeypatch):
    monkeypatch.setattr(T, "KLASOR", KLASOR)


@pytest.mark.asyncio
async def test_a_customer_list_asks_nothing_and_opens_every_item_as_a_receivable(env, monkeypatch):  # noqa: F811
    client, _ = env
    _h, org_id, _job, soru = await hazir(env, monkeypatch, "musteri.csv", "baslik")
    assert soru is None, soru
    items = await kalemler(client, org_id)
    assert len(items) == 6 and {i.direction for i in items} == {"receivable"}


@pytest.mark.asyncio
@pytest.mark.parametrize("ad", ["cari.csv", "tedarikci.csv"])
async def test_a_list_whose_header_does_not_prove_a_receivable_still_asks(env, monkeypatch, ad):  # noqa: F811
    """Tedarikçi listesi de sorar: yalnız giderli dosyada P&L geliri 0'dır, `pnl_agent` güveni 0,50 olur ve çalışma bekler
    (pilot provası 5, bulgu 9'un ilk denemesi). Soru, o bekletmeden hafiftir."""
    _h, _org, _job, soru = await hazir(env, monkeypatch, ad, "baslik")
    assert soru is not None


def test_only_the_unambiguous_words_prove_a_side():
    from app.services.ingest.acik_kalem import baslik_yonu

    assert [baslik_yonu(x) for x in ("Müşteri", "MÜŞTERİ ADI", "Customer Name")] == ["gelir"] * 3
    assert [baslik_yonu(x) for x in ("Tedarikçi", "Vendor", "Cari", "Firma", "Alıcı", "Satıcı", "Müşteri/Tedarikçi", None, "")] == [None] * 9
