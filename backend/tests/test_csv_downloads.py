"""Sahibin CSV indirmeleri: defter satırları ve açık kalemler; BOM, ISO tarih, düz sayı, toplam yok, başka şirket yok."""
from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime

import pytest_asyncio

from app.models.canonical_transaction import CanonicalTransaction
from app.models.open_item import OpenItem
from app.services.privacy.csv_export import amount
from tests.api_helpers import bellek_istemcisi, kullanici

LEDGER = "/api/v1/privacy/downloads/ledger.csv"
ITEMS = "/api/v1/privacy/downloads/open-items.csv"


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


def _rows(resp) -> list[dict[str, str]]:
    assert resp.content.startswith(b"\xef\xbb\xbf")  # BOM: Excel reads the Turkish letters
    return list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))


def _tx(org_id: str, **kw) -> CanonicalTransaction:
    base = {"org_id": org_id, "source_type": "t", "source_record_id": kw.pop("rid"), "amount_cents": 123450,
            "transaction_date": datetime(2026, 12, 3, tzinfo=UTC)}
    return CanonicalTransaction(**{**base, **kw})


def test_amounts_are_plain_numbers() -> None:
    assert amount(123450) == "1234.50" and amount(-5) == "-0.05" and amount(0) == "0.00" and amount(None) == ""


async def test_ledger_csv_owner_only_scoped_and_safe(client) -> None:
    owner, org_a, _ = await kullanici(client, "owa@csv-a.example.com")
    other, org_b, _ = await kullanici(client, "owb@csv-b.example.com")
    viewer, _, _ = await kullanici(client, "viewer@csv-c.example.com", role="analyst")
    async with client._maker() as db:
        db.add_all([
            _tx(org_a, rid="1", description="Yıldız Tekstil ödemesi", counterparty="Şişli", currency="TRY"),
            _tx(org_a, rid="2", description="=HYPERLINK(\"http://x\")", currency="USD", amount_cents=-500),
            _tx(org_b, rid="3", description="ZZOTHER"),
        ])
        await db.commit()
    resp = await client.get(LEDGER, headers=owner)
    assert resp.status_code == 200 and resp.headers["content-type"].startswith("text/csv")
    rows = _rows(resp)
    assert len(rows) == 2 and "ZZOTHER" not in resp.text
    by_cur = {r["currency"]: r for r in rows}
    assert by_cur["TRY"]["amount"] == "1234.50" and by_cur["TRY"]["date"] == "2026-12-03"
    assert by_cur["TRY"]["description"] == "Yıldız Tekstil ödemesi" and by_cur["TRY"]["counterparty"] == "Şişli"
    assert by_cur["USD"]["amount"] == "-5.00"
    assert by_cur["USD"]["description"].startswith("'=")  # never a live formula
    assert "total" not in resp.text.lower().split("\r\n")[0] and len(rows) == 2  # no summed row
    assert (await client.get(LEDGER)).status_code in (401, 403)
    assert (await client.get(LEDGER, headers=viewer)).status_code == 403
    assert "ZZOTHER" in (await client.get(LEDGER, headers=other)).text


async def test_open_items_csv_owner_only_scoped(client) -> None:
    owner, org_a, _ = await kullanici(client, "ita@items-a.example.com")
    other, org_b, _ = await kullanici(client, "itb@items-b.example.com")
    async with client._maker() as db:
        for org, tag, cents, cur in ((org_a, "A1", 60000_00, "TRY"), (org_a, "A2", 10000, "EUR"), (org_b, "ZZB", 1, "TRY")):
            db.add(OpenItem(org_id=org, direction="receivable", document_id=f"INV-{tag}", counterparty=f"Müşteri {tag}",
                            amount_cents=cents, paid_cents=2500 if tag == "A1" else 0, currency=cur,
                            issue_date=date(2026, 11, 1), due_date=date(2026, 12, 9)))
        await db.commit()
    resp = await client.get(ITEMS, headers=owner)
    rows = _rows(resp)
    assert resp.status_code == 200 and {r["document_id"] for r in rows} == {"INV-A1", "INV-A2"} and "ZZB" not in resp.text
    a1 = next(r for r in rows if r["document_id"] == "INV-A1")
    assert (a1["amount"], a1["paid"], a1["remaining"], a1["currency"]) == ("60000.00", "25.00", "59975.00", "TRY")
    assert a1["due_date"] == "2026-12-09" and a1["counterparty"] == "Müşteri A1"
    assert (await client.get(ITEMS)).status_code in (401, 403)
    assert "INV-A1" not in (await client.get(ITEMS, headers=other)).text
