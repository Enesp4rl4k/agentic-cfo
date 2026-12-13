"""Pilot re-audit Y7, Y9, Y10: the address of a new company is ASCII, a refused file is not listed as an analysis,
and the column check names the columns the way a person does."""
from __future__ import annotations

import pytest
import pytest_asyncio

from app.models.analysis_job import JobStatus
from app.services.csv_validator import CSVValidator
from app.services.org_provisioning import ascii_fold, slugify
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


@pytest.mark.parametrize("name,slug", [
    ("Kaya Mensucat AŞ", "kaya-mensucat-as"),
    ("Çağrı Güneş Öğütme Ürünleri", "cagri-gunes-ogutme-urunleri"),
    ("IŞIK İnşaat", "isik-insaat"),
    ("ığüöçş ĞÜÖÇŞ", "iguocs-guocs"),
    ("Café & Co.", "cafe-co"),
    ("   ", ""),
])
def test_slugs_are_ascii(name: str, slug: str) -> None:
    assert slugify(name) == slug
    assert slugify(name).isascii()


def test_ascii_fold_keeps_the_letters_a_person_would() -> None:
    assert ascii_fold("Şişli İstanbul") == "Sisli Istanbul"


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


def test_missing_required_columns_are_named_in_turkish_with_the_headers_found() -> None:
    result = CSVValidator.validate("Ad;Soyad;Şehir\nAli;Yılmaz;İzmir\n".encode(), "x.csv")
    messages = [i.message for i in result.row_issues if i.code == "MISSING_REQUIRED_COLUMN"]
    assert len(messages) == 2
    assert messages[0].startswith("Zorunlu sütun bulunamadı: Tarih.")
    assert messages[1].startswith("Zorunlu sütun bulunamadı: Tutar.")
    for m in messages:
        assert "Ad, Soyad, Şehir" in m
        assert "'date'" not in m and "'amount'" not in m
