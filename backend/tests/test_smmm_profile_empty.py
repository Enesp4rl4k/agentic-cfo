"""An accountant who has not registered a profile yet gets an answer, not an error.

`/smmm/profile` used to answer 404 for "no profile yet", which the browser logs as a failed request on a screen that is
working as intended (it shows "register your practice"). It now says `registered: false` with a 200; once a profile
exists nothing else changes. Role access is the route's own dependency, untouched here (tenant and access tests cover it).
"""

from __future__ import annotations

import pytest

from tests.api_helpers import kullanici

P = "/api/v1"


@pytest.mark.asyncio
async def test_no_profile_yet_is_a_200_that_says_so(client):
    h, _home, _uid = await kullanici(client, "bos-profil@x.com", role="owner")
    r = await client.get(f"{P}/smmm/profile", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["registered"] is False and body["profile"] is None and body["stats"] is None


@pytest.mark.asyncio
async def test_a_registered_profile_says_registered(client):
    h, _home, _uid = await kullanici(client, "dolu-profil@x.com", role="owner")
    reg = await client.post(f"{P}/smmm/register", json={"firma_adi": "Müşavirlik"}, headers=h)
    assert reg.status_code in (200, 201)
    body = (await client.get(f"{P}/smmm/profile", headers=h)).json()
    assert body["registered"] is True and body["profile"]["firma_adi"] == "Müşavirlik"
