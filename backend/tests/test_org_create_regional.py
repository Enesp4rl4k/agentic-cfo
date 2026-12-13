"""A company created at sign-up is a Turkish one, with the Turkish pack on.

Every organisation used to be created as US/USD with no regional pack: a firm
that had just signed up got 404 from e-Fatura and muhasebe and US tax rates.
"""
from __future__ import annotations

import pytest_asyncio

from app.models.analysis_job import JobStatus
from tests.api_helpers import bellek_istemcisi
from tests.radar_helpers import upload


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


async def _headers(client, email: str) -> dict[str, str]:
    await client.post("/api/v1/auth/register",
                      json={"email": email, "password": "StrongPassword123!", "full_name": "T"})
    token = (await client.post("/api/v1/auth/login",
                               json={"email": email, "password": "StrongPassword123!"})
             ).json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_a_new_company_is_turkish_by_default(client):
    headers = await _headers(client, "kobi@example.com")
    r = await client.post("/api/v1/org/create", json={"name": "Kobi A.Ş."}, headers=headers)
    assert r.status_code == 201, r.text
    from app.models.organization import Organization
    async with client._maker() as db:
        org = await db.get(Organization, r.json()["data"]["org_id"])
        assert (org.country_code, org.base_currency, org.locale) == ("TR", "TRY", "tr-TR")
        assert org.regional_packs == ["tr"]
    rates = (await client.get("/api/v1/org/me/tax-rates", headers=headers)).json()["data"]
    assert rates["country_code"] == "TR"


async def test_another_country_can_be_asked_for(client):
    headers = await _headers(client, "us@example.com")
    r = await client.post("/api/v1/org/create", json={"name": "Acme Inc", "country_code": "us"}, headers=headers)
    from app.models.organization import Organization
    async with client._maker() as db:
        org = await db.get(Organization, r.json()["data"]["org_id"])
        assert (org.country_code, org.regional_packs) == ("US", [])


async def test_a_new_company_gets_an_ascii_unique_address(client) -> None:
    headers = await _headers(client, "slug@example.com")
    first = await client.post("/api/v1/org/create", json={"name": "Kaya Mensucat AŞ"}, headers=headers)
    assert first.status_code == 201, first.text
    assert first.json()["data"]["slug"] == "kaya-mensucat-as"
    other = await _headers(client, "slug2@example.com")
    second = await client.post("/api/v1/org/create", json={"name": "Kaya Mensucat AŞ"}, headers=other)
    assert second.json()["data"]["slug"] == "kaya-mensucat-as-1"
    from app.services.org_provisioning import unique_slug
    async with client._maker() as db:
        assert await unique_slug(db, "Özel-Şirket") == "ozel-sirket"  # a slug someone chose is folded too
        assert await unique_slug(db, "demo-x") == "org-demo-x"


async def test_an_existing_turkish_slug_keeps_working(client) -> None:
    """No migration: a company that already has `kaya-mensucat-aş` is still found, shown and listed as it was."""
    from app.models.organization import Organization

    headers = await _headers(client, "eski@example.com")
    created = await client.post("/api/v1/org/create", json={"name": "Eski Firma"}, headers=headers)
    org_id = created.json()["data"]["org_id"]
    async with client._maker() as db:
        org = await db.get(Organization, org_id)
        org.slug = "kaya-mensucat-aş"
        await db.commit()
    me = await client.get("/api/v1/org/me", headers=headers)
    assert me.json()["data"]["slug"] == "kaya-mensucat-aş"


async def test_a_refused_file_is_marked_in_the_job_list(client) -> None:
    headers = await _headers(client, "okunamadi@example.com")
    org_id = (await client.post("/api/v1/org/create", json={"name": "Okunamaz A.Ş."}, headers=headers)).json()["data"]["org_id"]
    refused = await upload(client, org_id, meta={"unreadable": {"code": "no_transactions_read", "headers": ["a"], "rows": 3}},
                             status=JobStatus.FAILED, filename="toplanti-notlari.csv")
    done = await upload(client, org_id, filename="ekstre.csv")
    jobs = {j["job_id"]: j for j in (await client.get("/api/v1/jobs", headers=headers)).json()["data"]}
    assert jobs[refused]["unreadable"] is True
    assert jobs[done]["unreadable"] is False
