"""Prova 11 bulgu 6: the company is deleted by typing its name, not an English word; one pending request; a plain sole-owner message."""

from __future__ import annotations

from sqlalchemy import func, select

from app.models.erasure_record import OrgErasureRequest
from app.models.organization import Organization
from tests.test_erasure_flow import MEMBER, ORG, _owner_company


async def _rename(client, org: str, name: str) -> None:
    async with client._maker() as db:
        (await db.get(Organization, org)).name = name
        await db.commit()


async def test_the_owner_confirms_with_the_company_name_and_not_with_erase(client) -> None:
    hdr, org, _ = await _owner_company(client, "sil1@example.com")
    await _rename(client, org, "Deneme Defter Ltd.")
    asked = (await client.post(f"{ORG}/request", json={}, headers=hdr)).json()["data"]
    assert asked["confirmation_phrase"] == "Deneme Defter Ltd."
    rid = asked["request_id"]
    for wrong in ("ERASE sil1", "evet", "Deneme Defter"):
        assert (await client.post(f"{ORG}/{rid}/confirm", json={"confirmation_phrase": wrong}, headers=hdr)).status_code == 422
    async with client._maker() as db:
        assert (await db.get(OrgErasureRequest, rid)).status == "pending"  # nothing was scheduled by a wrong answer
    ok = await client.post(f"{ORG}/{rid}/confirm", json={"confirmation_phrase": "  deneme defter ltd. "}, headers=hdr)
    assert ok.status_code == 200 and ok.json()["data"]["status"] == "scheduled"


async def test_turkish_capitals_do_not_decide_the_confirmation(client) -> None:
    hdr, org, _ = await _owner_company(client, "sil2@example.com")
    await _rename(client, org, "İpek Işık Ticaret")
    asked = (await client.post(f"{ORG}/request", json={}, headers=hdr)).json()["data"]
    ok = await client.post(f"{ORG}/{asked['request_id']}/confirm", json={"confirmation_phrase": "ipek ışık ticaret"}, headers=hdr)
    assert ok.status_code == 200


async def test_a_name_too_short_to_be_a_check_asks_for_sil(client) -> None:
    hdr, org, _ = await _owner_company(client, "sil3@example.com")
    await _rename(client, org, "AB")
    asked = (await client.post(f"{ORG}/request", json={}, headers=hdr)).json()["data"]
    assert asked["confirmation_phrase"] == "SİL"


async def test_pressing_request_twice_leaves_one_waiting_request(client) -> None:
    hdr, org, _ = await _owner_company(client, "sil4@example.com")
    first = (await client.post(f"{ORG}/request", json={}, headers=hdr)).json()["data"]
    second = (await client.post(f"{ORG}/request", json={}, headers=hdr)).json()["data"]
    assert first["request_id"] == second["request_id"]
    async with client._maker() as db:
        n = (await db.execute(select(func.count()).select_from(OrgErasureRequest).where(
            OrgErasureRequest.target_org_id == org, OrgErasureRequest.status == "pending"))).scalar_one()
    assert n == 1


async def test_a_sole_owner_is_told_the_one_thing_to_do_first(client) -> None:
    hdr, _org, _ = await _owner_company(client, "sil5@example.com")
    refused = await client.post(MEMBER, json={"confirmation": "sil5@example.com"}, headers=hdr)
    assert refused.status_code == 409
    text = refused.text
    assert "sole_owner:" in text
    assert "şirket verisinin silinmesini isteyin" in text and "şirketle birlikte silinir" in text
    assert "devredin" not in text  # the pilot cannot add a second owner: it is not offered as a step
