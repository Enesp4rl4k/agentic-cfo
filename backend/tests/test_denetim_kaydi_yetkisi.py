"""Denetim kaydı uçları şirketin değil platformundur.

`audit_logs` tablosunda şirket sütunu yok: her satır bütün şirketlerin
isteklerinden biridir (kullanıcı e-postası, IP, istek yolu). Üç uç yalnız
"rol owner/admin mi" diye bakıyordu; A şirketinin sahibi B şirketinin
kullanıcılarının e-postasını ve IP'sini listeleyip CSV olarak indirebiliyordu.

Kural: bu uçlar yalnız platform operatörüne açıktır (PLATFORM_OPERATOR_EMAILS).
Bir şirket sahibi operatör değildir.
"""

from __future__ import annotations

import pytest
import pytest_asyncio

from app.config import get_settings
from app.models.audit_log import AuditLog
from tests.api_helpers import bellek_istemcisi, kullanici

API = "/api/v1"
OPS = "ops@tiphys.io"
VICTIM = "muhasebe@baska-sirket.example"
ROUTES = ("/security/audit-events", "/security/audit-export", "/security/audit-report")


@pytest_asyncio.fixture
async def client(monkeypatch):
    async with bellek_istemcisi() as c:
        monkeypatch.setattr(get_settings(), "platform_operator_emails", OPS)
        async with c._maker() as db:
            db.add(AuditLog(
                user_id="u-b", user_email=VICTIM, user_role="owner", action="POST /api/v1/upload",
                resource="/api/v1/upload", response_status=200, ip_address="203.0.113.7",
            ))
            await db.commit()
        yield c


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("role", ["owner", "admin"])
async def test_a_company_owner_or_admin_cannot_read_the_platform_audit_log(client, route, role):
    headers, _, _ = await kullanici(client, f"{role}@a-sirketi.example", role=role)
    res = await client.get(f"{API}{route}", headers=headers)
    assert res.status_code == 403
    assert VICTIM not in res.text and "203.0.113.7" not in res.text


@pytest.mark.parametrize("route", ROUTES)
async def test_the_platform_operator_can_read_it(client, route):
    headers, _, _ = await kullanici(client, OPS)
    res = await client.get(f"{API}{route}", headers=headers)
    assert res.status_code == 200


async def test_the_operator_sees_the_rows_and_the_export_carries_them(client):
    headers, _, _ = await kullanici(client, OPS)
    events = (await client.get(f"{API}/security/audit-events", headers=headers)).json()["data"]["events"]
    assert VICTIM in {e["user_email"] for e in events}
    export = await client.get(f"{API}/security/audit-export", headers=headers)
    assert export.headers["content-type"].startswith("text/csv") and VICTIM in export.text


@pytest.mark.parametrize("route", ROUTES)
async def test_no_token_no_audit_log(client, route):
    assert (await client.get(f"{API}{route}")).status_code == 401
