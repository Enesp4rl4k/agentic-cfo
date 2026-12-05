"""A request for something that is not the caller's is a 404, not a 500 "try again".

`benchmark_from_org` and `board_deck_pdf` raise their 404 inside a `try` whose broad `except Exception` answers
500 and logs a traceback; each lets an `HTTPException` through first.
"""
from __future__ import annotations

import pytest
import pytest_asyncio

from tests.api_helpers import bellek_istemcisi, kullanici


@pytest_asyncio.fixture
async def client():
    async with bellek_istemcisi() as c:
        yield c


@pytest.mark.asyncio
async def test_board_deck_pdf_for_a_missing_job_is_404(client) -> None:
    headers, _org, _uid = await kullanici(client, "bd@example.com")
    r = await client.post("/api/v1/advanced/board-deck-pdf", json={"job_id": "yok-boyle-bir-analiz"}, headers=headers)
    assert r.status_code == 404, r.text
    assert "oluşturulamadı" not in r.text


@pytest.mark.asyncio
async def test_benchmark_from_another_company_is_404(client) -> None:
    headers, _org, _uid = await kullanici(client, "bm@example.com")
    _h2, other_org, _u2 = await kullanici(client, "bm2@example.com")
    r = await client.post("/api/v1/benchmark/from-org", json={"org_id": other_org}, headers=headers)
    assert r.status_code == 404, r.text
    assert "Kayıt bulunamadı." in r.text
