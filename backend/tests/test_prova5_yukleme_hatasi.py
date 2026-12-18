"""Pilot rehearsal 5 (2026-12-18): a file the product cannot read ends in one plain sentence about the file."""
from __future__ import annotations

import pytest

from tests.test_ingest import _login

RANDOM_PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"   # the rehearsal's file: a catalog, no pages
BINARY_AS_CSV = b"MZ\x90\x00\x03\x00\x00\x00" + bytes(range(128, 256)) * 6 + b"\x00\x01\xff\xfe"
FILE_SENTENCE_MAX = 220


def _entry(body: dict) -> dict:
    return body["data"]["dosyalar"][0]


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/api/v1/veri/onizle", "/api/v1/veri/ekle"], ids=["onizle", "ekle"])
@pytest.mark.parametrize("name,data,mime", [
    pytest.param("rastgele.pdf", RANDOM_PDF, "application/pdf", id="pdf"),
    pytest.param("ikili.csv", BINARY_AS_CSV, "text/csv", id="ikili-csv"),
])
async def test_an_unreadable_file_is_refused_in_one_plain_sentence(client, path, name, data, mime):
    h = await _login(client)
    r = await client.post(path, files=[("files", (name, data, mime))], headers=h)
    assert r.status_code in (200, 201), r.text           # never a 500: the server answers about the file
    entry = _entry(r.json())
    assert entry["durum"] in ("reddedildi", "taninmadi"), entry
    sentence = entry["mesaj"]
    assert sentence and len(sentence) <= FILE_SENTENCE_MAX, sentence
    assert "MZ" not in sentence and "�" not in sentence and "ÿ" not in sentence
    assert all(ch.isprintable() for ch in sentence), sentence
    assert "HTTP" not in sentence and "Traceback" not in sentence
    assert name in sentence or "dosya" in sentence.lower()


@pytest.mark.asyncio
async def test_an_unexpected_error_still_carries_the_cors_headers_so_the_page_does_not_blame_the_network():
    """A 500 built outside the CORS middleware reached the browser without them: it saw a network failure."""
    from starlette.requests import Request

    from app.main import global_unhandled_exception_handler, settings

    origin = settings.cors_origins[0]
    scope = {"type": "http", "method": "POST", "path": "/x", "headers": [(b"origin", origin.encode())], "query_string": b""}
    reply = await global_unhandled_exception_handler(Request(scope), RuntimeError("x"))
    assert reply.status_code == 500
    assert reply.headers["access-control-allow-origin"] == origin
    stranger = {**scope, "headers": [(b"origin", b"https://baska.example")]}
    assert "access-control-allow-origin" not in (await global_unhandled_exception_handler(Request(stranger), RuntimeError("x"))).headers
