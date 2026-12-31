"""Nakit radarı, açıkça ödenmiş dönemi yeniden saymaz; emin değilse sayar.

Maaşın olağan günü 30; bu ay 28'inde ödendi, ekstre 29'unda yüklendi. Radar ayın
30'una aynı maaşı bir kez daha çıkış koyuyordu: para kasadan zaten çıkmış, kapanış
bakiyesi bunu gösteriyor, yani ödeme iki kez düşülüyordu. 28'inde vadesi gelen KDV
26'sında ödendiğinde de aynısı.

Kural bilerek dardır, çünkü yanlış yöndeki hata daha pahalıdır: gerçekten gelecek
bir ödemeyi radardan gizlemek, bir ödemeyi iki kez saymaktan kötüdür. Bir dönem
ancak şunların hepsi görülürse kapanır:

- düzenli ödeme: düzen aylık (her ödeme ayrı bir ayda), ödeme olağan gününden en
  çok 7 gün önce ve çapa tarihinden sonra değil, ondan önceki ödeme yaklaşık bir ay
  geride ve o da kendi gününde yapılmış (yani bu ödeme, geç kalmış önceki ay değil);
- vergi/SGK: ödeme vadeden en çok 3 gün önce ve çapa tarihine kadar, olağan tutarın en
  az %90'ı, taksit / yapılandırma / gecikme / KDV2 / tecil / Bağ-Kur değil, bu vergi hiçbir
  ayda iki kez ödenmemiş, ve bir önceki vade de kendi penceresinde ödenmiş.

Aşağıdaki "gizlenmez" testlerinin her biri, daha gevşek bir kuralın gerçek bir
ödemeyi sildiği bir durumdur.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
import pytest_asyncio

from app.models.canonical_transaction import CanonicalTransaction
from app.services.cash_radar import compute_cash_radar
from app.services.recurring_obligations import (
    RecurringObligation,
    detect_recurring_obligations,
    project_recurring_obligations,
)
from app.services.tax_calendar import project_tax_obligations
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.radar_helpers import statement as _statement
from tests.radar_helpers import upload as _upload


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _ob(day: int, last: date | None, previous: date | None, *, monthly: bool = True) -> RecurringObligation:
    return RecurringObligation(
        key="odeme", label="ÖDEME", counterparty=None, amount_cents=120_000_00, day_of_month=day,
        observed_months_count=3, source_row_ids=["a", "b", "c"], last_seen=last, previous_seen=previous,
        monthly=monthly,
    )


def _dates(ob: RecurringObligation, anchor: date) -> list[date]:
    return [p.expected_date for p in project_recurring_obligations([ob], anchor, 13)]


def _cash(org: str, n: int, day: tuple[int, int, int], cents: int, desc: str, cp: str | None = None):
    return CanonicalTransaction(
        org_id=org, source_type="t", source_record_id=f"{org}-{n}",
        transaction_date=datetime(*day, tzinfo=UTC), amount_cents=cents, currency="TRY",
        direction="expense", category="x", counterparty=cp, description=desc, confidence=90,
        ledger_status="active", basis="cash",
    )


# ── düzenli ödeme: atlanan (asıl hedef) ───────────────────────────────────────

def test_a_salary_paid_two_days_early_is_not_projected_again_this_month():
    out = _dates(_ob(30, date(2026, 1, 28), date(2025, 12, 30)), date(2026, 1, 29))
    assert date(2026, 1, 30) not in out
    assert out[:2] == [date(2026, 2, 28), date(2026, 3, 30)]


def test_a_salary_paid_on_its_day_is_not_projected_again_that_day():
    assert date(2026, 1, 30) not in _dates(_ob(30, date(2026, 1, 30), date(2025, 12, 30)), date(2026, 1, 30))


# ── düzenli ödeme: gizlenmez ──────────────────────────────────────────────────

@pytest.mark.parametrize(
    ("day", "last", "previous", "anchor", "still_due"),
    [
        # Kira günü 5; Ocak kirası geç ödendi: 5 Şubat hâlâ beklenir.
        (5, date(2026, 1, 21), date(2025, 12, 5), date(2026, 1, 22), date(2026, 2, 5)),
        (5, date(2026, 1, 25), date(2025, 12, 5), date(2026, 1, 26), date(2026, 2, 5)),
        (5, date(2026, 1, 30), date(2025, 12, 5), date(2026, 1, 31), date(2026, 2, 5)),
        # Kira günü 1; Ocak kirası geç ödendi: 1 Şubat hâlâ beklenir.
        (1, date(2026, 1, 17), date(2025, 12, 1), date(2026, 1, 18), date(2026, 2, 1)),
        (1, date(2026, 1, 26), date(2025, 12, 1), date(2026, 1, 27), date(2026, 2, 1)),
        # Ayın 2'sinde ödenen, geçen ayın geciken maaşıdır.
        (30, date(2026, 1, 2), date(2025, 11, 30), date(2026, 1, 3), date(2026, 1, 30)),
        # Bu ay henüz ödenmedi.
        (30, date(2025, 12, 30), date(2025, 11, 30), date(2026, 1, 29), date(2026, 1, 30)),
        # Haftalık ödeme (olağan gün 16): 6 Şubat ödemesi 16 Şubat'ı kapatmaz.
        (16, date(2026, 2, 6), date(2026, 1, 30), date(2026, 2, 7), date(2026, 2, 16)),
        # Bir hafta önceki ödeme, 9 gün sonraki günü kapatmaz (7 günden uzak).
        (30, date(2026, 1, 21), date(2025, 12, 30), date(2026, 1, 22), date(2026, 1, 30)),
    ],
)
def test_a_payment_still_to_come_is_not_hidden(day, last, previous, anchor, still_due):
    assert still_due in _dates(_ob(day, last, previous), anchor)


def test_a_pattern_that_is_not_monthly_is_never_skipped():
    """Ayda iki ödeme (15 ve 30): 28'indeki ödeme ne olursa olsun 30'u kapatmaz."""
    ob = _ob(30, date(2026, 1, 28), date(2025, 12, 30), monthly=False)
    assert date(2026, 1, 30) in _dates(ob, date(2026, 1, 29))


def test_an_obligation_built_without_its_history_is_projected_as_before():
    bare = RecurringObligation(
        key="k", label="K", counterparty=None, amount_cents=1, day_of_month=30,
        observed_months_count=3, source_row_ids=[], last_seen=date(2026, 1, 28),
    )
    assert date(2026, 1, 30) in _dates(bare, date(2026, 1, 29))
    assert date(2026, 1, 30) in _dates(_ob(30, None, None), date(2026, 1, 29))


async def _detected(client, org: str, days: list[tuple[int, int, int]], desc: str) -> RecurringObligation:
    async with client._maker() as db:
        db.add_all([_cash(org, i, d, 120_000_00, desc, "Karşı Taraf") for i, d in enumerate(days)])
        await db.commit()
        (found,) = await detect_recurring_obligations(db, org)
    return found


async def test_twice_a_month_the_fifteenth_does_not_hide_the_thirtieth(client):
    """Aynı anahtar, benzer tutar, ayda iki ödeme: 15 Ocak ödemesi 30 Ocak'ı gizlemez."""
    found = await _detected(
        client, "ayda-iki",
        [(2025, 10, 30), (2025, 11, 15), (2025, 11, 30), (2025, 12, 15), (2025, 12, 30), (2026, 1, 15)],
        "AVANS VE MAAS",
    )
    assert found.day_of_month == 30 and found.monthly is False
    assert date(2026, 1, 30) in [p.expected_date for p in project_recurring_obligations([found], date(2026, 1, 16), 13)]


async def test_the_detector_says_a_monthly_salary_is_monthly(client):
    found = await _detected(
        client, "aylik", [(2025, 10, 30), (2025, 11, 30), (2025, 12, 30), (2026, 1, 28)], "PERSONEL MAAS"
    )
    assert found.monthly is True
    assert (found.previous_seen, found.last_seen) == (date(2025, 12, 30), date(2026, 1, 28))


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

KDV = "VERGI DAIRESI KDV ODEMESI"
SGK = "SGK PRIM ODEMESI"
USUAL = 1_800_000


async def _due(client, org: str, rows: list[tuple[tuple[int, int, int], int, str]], anchor: date, kind: str) -> list[date]:
    async with client._maker() as db:
        db.add_all([_cash(org, i, day, cents, desc, "GIB") for i, (day, cents, desc) in enumerate(rows)])
        await db.commit()
        out = await project_tax_obligations(db, org, anchor, 13)
    return [p.expected_date for p in out if p.tax_type == kind]


KDV_HISTORY = [((2025, 11, 26), USUAL, KDV), ((2025, 12, 26), USUAL, KDV)]
SGK_HISTORY = [((2025, 11, 28), USUAL, SGK), ((2025, 12, 29), USUAL, SGK)]


async def test_kdv_paid_two_days_before_its_deadline_is_not_projected_again(client):
    out = await _due(client, "kdv-odendi", [*KDV_HISTORY, ((2026, 1, 26), USUAL, KDV)], date(2026, 1, 27), "kdv")
    assert date(2026, 1, 28) not in out
    assert out[0] == date(2026, 3, 2)   # 28 Şubat Cumartesi: bir sonraki iş günü


async def test_sgk_paid_just_before_its_deadline_is_not_projected_again(client):
    anchor = date(2026, 1, 31)   # 31 Ocak Cumartesi: vade 2 Şubat
    unpaid = await _due(client, "sgk-bekliyor", SGK_HISTORY, anchor, "sgk")
    paid = await _due(client, "sgk-odendi", [*SGK_HISTORY, ((2026, 1, 30), USUAL, SGK)], anchor, "sgk")
    assert paid == unpaid[1:]


async def test_kdv_not_yet_paid_is_still_projected(client):
    assert date(2026, 1, 28) in await _due(client, "kdv-bekliyor", KDV_HISTORY, date(2026, 1, 27), "kdv")


@pytest.mark.parametrize(
    ("org", "rows", "anchor"),
    [
        # 14 Ocak'ta ödenen, GECİKEN Aralık KDV'sidir (28 Aralık vadesi ödenmemişti).
        ("gec-14", [((2025, 11, 26), USUAL, KDV), ((2026, 1, 14), USUAL, KDV)], date(2026, 1, 15)),
        # 22 Ocak'ta ödense de: bir önceki vadenin ayrı ödemesi yok.
        ("gec-22", [((2025, 11, 26), USUAL, KDV), ((2026, 1, 22), USUAL, KDV)], date(2026, 1, 23)),
        ("kdv2", [*KDV_HISTORY, ((2026, 1, 26), USUAL, "VERGI DAIRESI KDV2 ODEMESI")], date(2026, 1, 27)),
        ("taksit", [*KDV_HISTORY, ((2026, 1, 26), USUAL, "VERGI DAIRESI KDV YAPILANDIRMA TAKSIT")], date(2026, 1, 27)),
        ("zam", [*KDV_HISTORY, ((2026, 1, 26), USUAL, "VERGI DAIRESI KDV GECIKME ZAMMI")], date(2026, 1, 27)),
        # Küçük bir ödeme asıl vadeyi silmez.
        ("kucuk", [*KDV_HISTORY, ((2026, 1, 26), 100_000, KDV)], date(2026, 1, 27)),
        # Vadeden 9 gün önce: pencerenin dışında.
        ("erken", [((2025, 11, 19), USUAL, KDV), ((2025, 12, 19), USUAL, KDV), ((2026, 1, 19), USUAL, KDV)],
         date(2026, 1, 20)),
    ],
)
async def test_a_kdv_deadline_still_to_come_is_not_hidden(client, org, rows, anchor):
    assert date(2026, 1, 28) in await _due(client, org, rows, anchor, "kdv")


@pytest.mark.parametrize(
    ("org", "desc"),
    [
        ("bagkur", "BAGKUR PRIM ODEMESI"),
        ("sgk-taksit", "SGK YAPILANDIRMA TAKSIT ODEMESI"),
        ("muhtasar", "VERGI DAIRESI MUHTASAR VE PRIM HIZMET BEYANNAMESI"),
    ],
)
async def test_an_sgk_deadline_is_not_closed_by_another_kind_of_payment(client, org, desc):
    anchor = date(2026, 1, 30)
    unpaid = await _due(client, f"{org}-kontrol", SGK_HISTORY, anchor, "sgk")
    with_other = await _due(client, org, [*SGK_HISTORY, ((2026, 1, 29), USUAL, desc)], anchor, "sgk")
    assert with_other == unpaid


# ── ikinci inceleme turu ──────────────────────────────────────────────────────

def test_a_payment_after_the_anchor_does_not_close_anything():
    """Çapa 26 Ocak: açılış bakiyesi 28 Ocak ödemesini içermez, 30 Ocak maaşı radarda kalır."""
    ob = _ob(30, date(2026, 1, 28), date(2025, 12, 30))
    assert date(2026, 1, 30) in _dates(ob, date(2026, 1, 26))
    assert date(2026, 1, 30) not in _dates(ob, date(2026, 1, 28))


def test_two_late_payments_in_a_row_do_not_close_the_next_month():
    """Kira günü 5: 5 Kasım, 28 Aralık (geç), 30 Ocak (geç) → 5 Şubat hâlâ beklenir."""
    ob = _ob(5, date(2026, 1, 30), date(2025, 12, 28))
    assert date(2026, 2, 5) in _dates(ob, date(2026, 1, 31))


def test_the_payment_before_must_itself_be_on_time():
    on_time = _ob(30, date(2026, 1, 28), date(2025, 12, 29))
    late_before = _ob(30, date(2026, 1, 28), date(2026, 1, 3))
    assert date(2026, 1, 30) not in _dates(on_time, date(2026, 1, 29))
    assert date(2026, 1, 30) in _dates(late_before, date(2026, 1, 29))


async def test_kdv_paid_five_days_early_month_after_month_is_not_closed(client):
    """25 Kasım / 24 Aralık / 23 Ocak: erken ödeme mi, hep bir ay geç ödeme mi bilinemez; vade görünür."""
    rows = [((2025, 11, 25), USUAL, KDV), ((2025, 12, 24), USUAL, KDV), ((2026, 1, 23), USUAL, KDV)]
    assert date(2026, 1, 28) in await _due(client, "art-arda", rows, date(2026, 1, 24), "kdv")


@pytest.mark.parametrize(
    ("org", "desc"),
    [
        ("2nolu", "VERGI DAIRESI 2 NOLU KDV BEYANNAMESI"),
        ("sorumlu", "VERGİ DAİRESİ KDV TEVKİFATI SORUMLU SIFATIYLA"),
        ("ertelenen", "VERGI DAIRESI ERTELENEN KDV"),
        ("tecil", "VERGİ DAİRESİ KDV 6183 TECİL"),
        ("tecil-ascii", "VERGI DAIRESI KDV TECIL ODEMESI"),
    ],
)
async def test_another_kind_of_kdv_payment_does_not_close_the_deadline(client, org, desc):
    rows = [*KDV_HISTORY, ((2026, 1, 26), USUAL, desc)]
    assert date(2026, 1, 28) in await _due(client, org, rows, date(2026, 1, 27), "kdv")


async def test_a_tax_paid_twice_in_some_month_is_never_skipped(client):
    """İki işyeri: aynı ayda iki olağan SGK ödemesi görülmüş; biri ödendi diye vade kapanmaz."""
    anchor = date(2026, 1, 31)
    history = [*SGK_HISTORY, ((2025, 12, 30), USUAL, SGK)]
    unpaid = await _due(client, "iki-isyeri-kontrol", history, anchor, "sgk")
    paid_one = await _due(client, "iki-isyeri", [*history, ((2026, 1, 30), USUAL, SGK)], anchor, "sgk")
    assert paid_one == unpaid


@pytest.mark.parametrize(("share", "closes"), [(0.60, False), (0.89, False), (0.95, True)])
async def test_a_partial_tax_payment_does_not_close_the_deadline(client, share, closes):
    rows = [*KDV_HISTORY, ((2025, 10, 27), USUAL, KDV), ((2026, 1, 26), int(USUAL * share), KDV)]
    out = await _due(client, f"kismi-{int(share * 100)}", rows, date(2026, 1, 27), "kdv")
    assert (date(2026, 1, 28) not in out) is closes


async def test_provisional_tax_paid_the_day_before_is_not_projected_again(client):
    desc = "VERGI DAIRESI GECICI VERGI"
    history = [((2025, 8, 15), 500_000, desc), ((2025, 11, 15), 500_000, desc)]
    anchor = date(2026, 2, 16)
    assert date(2026, 2, 17) in await _due(client, "gecici-bekliyor", history, anchor, "gecici_vergi")
    paid = await _due(client, "gecici-odendi", [*history, ((2026, 2, 16), 500_000, desc)], anchor, "gecici_vergi")
    assert date(2026, 2, 17) not in paid


async def test_muhtasar_paid_two_days_early_is_not_projected_again(client):
    desc = "VERGI DAIRESI MUHTASAR ODEMESI"
    history = [((2025, 11, 25), 700_000, desc), ((2025, 12, 25), 700_000, desc)]
    anchor = date(2026, 1, 25)
    assert date(2026, 1, 26) in await _due(client, "muhtasar-bekliyor", history, anchor, "muhtasar")
    paid = await _due(client, "muhtasar-odendi", [*history, ((2026, 1, 24), 700_000, desc)], anchor, "muhtasar")
    assert date(2026, 1, 26) not in paid and paid


# ── üçüncü inceleme turu: farklı boyda iki işyeri ─────────────────────────────

MERKEZ, SUBE = 1_800_000, 1_000_000
IKI_ISYERI = [
    ((2025, 11, 28), MERKEZ, SGK), ((2025, 11, 28), SUBE, SGK),
    ((2025, 12, 29), MERKEZ, SGK), ((2025, 12, 29), SUBE, SGK),
]


@pytest.mark.parametrize(("org", "first_paid"), [("merkez-once", MERKEZ), ("sube-once", SUBE)])
async def test_two_workplaces_of_different_size_one_paid_does_not_close_the_deadline(client, org, first_paid):
    """SGK merkez 18.000 + şube 10.000: biri 30 Ocak'ta ödendi, diğeri hâlâ gelecek; 2 Şubat vadesi görünür."""
    anchor = date(2026, 1, 31)
    unpaid = await _due(client, f"{org}-kontrol", IKI_ISYERI, anchor, "sgk")
    one_paid = await _due(client, org, [*IKI_ISYERI, ((2026, 1, 30), first_paid, SGK)], anchor, "sgk")
    assert unpaid and one_paid == unpaid
