"""Nakit radarı bu dönem zaten ödenmiş düzenli ödemeyi ve vergiyi yeniden saymaz.

Maaşın olağan günü 30; bu ay 28'inde ödendi, ekstre 29'unda yüklendi. Radar ayın
30'una aynı maaşı bir kez daha çıkış olarak koyuyordu: para kasadan zaten çıkmış,
kapanış bakiyesi bunu zaten gösteriyor, yani ödeme iki kez düşülüyordu. Vergi
takviminde de aynısı: 28'inde vadesi gelen KDV 26'sında ödendiyse satır duruyordu.

Kural dar tutuldu: ödeme, projekte edilen güne bir önceki dönemin gününden daha
yakınsa o dönem ödenmiş sayılır. Ayın 2'sinde yapılmış bir ödeme (geçen ayın
geciken maaşı) bu ayın 30'unu kapatmaz.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest_asyncio

from app.models.canonical_transaction import CanonicalTransaction
from app.services.cash_radar import compute_cash_radar
from app.services.recurring_obligations import RecurringObligation, project_recurring_obligations
from app.services.tax_calendar import project_tax_obligations
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement as _statement
from tests.radar_helpers import upload as _upload


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _maas(last_seen: date | None, day: int = 30) -> RecurringObligation:
    return RecurringObligation(
        key="maas", label="MAAŞ ÖDEMESİ", counterparty=None, amount_cents=120_000_00,
        day_of_month=day, observed_months_count=3, source_row_ids=["a", "b", "c"], last_seen=last_seen,
    )


def _dates(ob: RecurringObligation, anchor: date) -> list[date]:
    return [p.expected_date for p in project_recurring_obligations([ob], anchor, 13)]


# ── düzenli ödemeler ──────────────────────────────────────────────────────────

def test_a_salary_paid_two_days_early_is_not_projected_again_this_month():
    out = _dates(_maas(date(2026, 1, 28)), date(2026, 1, 29))
    assert date(2026, 1, 30) not in out
    assert out[:2] == [date(2026, 2, 28), date(2026, 3, 30)]


def test_a_salary_paid_on_its_day_is_not_projected_again_that_day():
    assert date(2026, 1, 30) not in _dates(_maas(date(2026, 1, 30)), date(2026, 1, 30))


def test_last_months_late_salary_does_not_close_this_month():
    """2 Ocak'ta ödenen, Aralık'ın geciken maaşıdır: Ocak'ın 30'u hâlâ beklenir."""
    assert date(2026, 1, 30) in _dates(_maas(date(2026, 1, 2)), date(2026, 1, 3))


def test_a_payment_not_yet_made_this_month_is_still_projected():
    assert date(2026, 1, 30) in _dates(_maas(date(2025, 12, 30)), date(2026, 1, 29))


def test_rent_paid_just_before_the_first_closes_the_coming_month():
    """Olağan günü ayın 1'i olan kira 30 Ocak'ta ödendi: 1 Şubat yeniden sayılmaz."""
    out = _dates(_maas(date(2026, 1, 30), day=1), date(2026, 1, 31))
    assert date(2026, 2, 1) not in out
    assert out[0] == date(2026, 3, 1)


def test_an_obligation_with_no_last_seen_is_projected_as_before():
    assert date(2026, 1, 30) in _dates(_maas(None), date(2026, 1, 29))


async def test_the_radar_does_not_add_the_paid_salary_to_week_one(client):
    _, org_id, _ = await kullanici(client, "bu_ay_odenen@example.com")
    await _upload(client, org_id, meta=_statement("2026-01-29", 500_000_00))
    await _upload(
        client, org_id,
        *(
            {"amount_cents": 120_000_00, "type": "expense", "category": "payroll",
             "description": "PERSONEL MAAŞ ÖDEMESİ", "counterparty": "Bordro", "transaction_date": day}
            for day in ("2025-10-30", "2025-11-30", "2025-12-30", "2026-01-28")
        ),
    )
    async with client._maker() as db:
        radar = await compute_cash_radar(db, org_id, anchor_date=date(2026, 1, 29))
    recurring = [i for w in radar.weeks for i in w.payables if i.get("instrument") == "recurring"]
    assert recurring, "maaş hâlâ düzenli ödeme olarak tanınmalı"
    assert "2026-01-30" not in {i["expected_date"] for i in recurring}
    assert not [i for i in radar.weeks[0].payables if i.get("instrument") == "recurring"]


# ── vergi takvimi ─────────────────────────────────────────────────────────────

def _kdv(org: str, n: int, day: tuple[int, int, int]):
    return CanonicalTransaction(
        org_id=org, source_type="t", source_record_id=f"{org}-{n}",
        transaction_date=datetime(*day, tzinfo=UTC), amount_cents=1_800_000, currency="TRY",
        direction="expense", category="x", counterparty="GIB", description="VERGI DAIRESI KDV ODEMESI",
        confidence=90, ledger_status="active", basis="cash",
    )


async def _kdv_dates(client, org: str, days: list[tuple[int, int, int]], anchor: date) -> list[date]:
    async with client._maker() as db:
        db.add_all([_kdv(org, i, d) for i, d in enumerate(days)])
        await db.commit()
        out = await project_tax_obligations(db, org, anchor, 13)
    return [p.expected_date for p in out if p.tax_type == "kdv"]


async def test_kdv_paid_two_days_before_its_deadline_is_not_projected_again(client):
    out = await _kdv_dates(
        client, "kdv-odendi", [(2025, 11, 26), (2025, 12, 26), (2026, 1, 26)], date(2026, 1, 27)
    )
    assert date(2026, 1, 28) not in out
    assert out[0] == date(2026, 3, 2)   # 28 Şubat Cumartesi: bir sonraki iş günü


async def test_kdv_paid_late_for_last_month_does_not_close_this_months_deadline(client):
    """2 Ocak'taki ödeme 28 Aralık vadesinin gecikmesidir; 28 Ocak hâlâ beklenir."""
    out = await _kdv_dates(client, "kdv-gec", [(2025, 11, 26), (2026, 1, 2)], date(2026, 1, 5))
    assert date(2026, 1, 28) in out


async def test_kdv_not_yet_paid_is_still_projected(client):
    out = await _kdv_dates(client, "kdv-bekliyor", [(2025, 11, 26), (2025, 12, 26)], date(2026, 1, 27))
    assert date(2026, 1, 28) in out
