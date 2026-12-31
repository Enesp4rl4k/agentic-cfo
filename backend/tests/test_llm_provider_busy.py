"""A provider that answers 429 (or keeps failing: 5xx, timeout) is a reasoned, retryable 503, never an unhandled 500.

The gateway retried and then raised a bare `RuntimeError("LLM call failed after N attempts: <provider text>")`. No
handler knew it, so `/chat/job/{id}` answered the generic 500 ("Beklenmeyen bir hata oluştu") for what is a busy
provider: the user could not tell that waiting a minute is the whole fix. Fake transport only.
"""
from __future__ import annotations

from typing import Any

import pytest

from tests.api_helpers import bellek_istemcisi, kullanici
from tests.llm_egress_harness import Recorder, open_world
from tests.test_service_unavailable import _job_with_dashboard

PROVIDER_TEXT = "Rate limit reached for org-SECRET123 on tokens per min; sk-live-CANARY"
QUESTION = {"question": "Bu yıl hangi pazara açılmalıyız, neden?"}


class _HTTPError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class _Boom:
    def __init__(self, exc: BaseException) -> None:
        self.exc = exc

    async def ainvoke(self, messages: list[Any]) -> Any:
        raise self.exc


class APIConnectionError(Exception):
    """Named like the SDK's own: no HTTP status, the provider was never reached."""


@pytest.mark.parametrize(("exc", "status", "busy"), [
    (_HTTPError(PROVIDER_TEXT, 429), 429, True),
    (_HTTPError(PROVIDER_TEXT, 408), 408, True),
    (_HTTPError(PROVIDER_TEXT, 500), 500, True),
    (_HTTPError(PROVIDER_TEXT, 503), 503, True),
    (TimeoutError(), None, True),
    (ConnectionError(PROVIDER_TEXT), None, True),
    (APIConnectionError(PROVIDER_TEXT), None, True),
    (_HTTPError(PROVIDER_TEXT, 400), 400, False),   # refused, not busy: stays LLMUnavailable, as before
])
async def test_the_gateway_names_a_busy_provider(monkeypatch, exc, status, busy) -> None:
    from app.platform import model_gateway as mg

    async with open_world(monkeypatch, Recorder(), tenant=True):
        monkeypatch.setattr(mg, "_build_client", lambda cfg, temperature, max_tokens: _Boom(exc))
        monkeypatch.setattr(mg, "_persist_call_log", lambda **kw: None)
        with pytest.raises(RuntimeError) as caught:
            await mg.complete(task="deep_analysis", prompt="özet", max_attempts=1)
    assert isinstance(caught.value, mg.LLMProviderBusy) is busy
    assert isinstance(caught.value, mg.LLMUnavailable) is (not busy)
    if busy:
        assert caught.value.status_code == status
        # still a RuntimeError and never an LLMUnavailable: every existing `except` keeps its meaning
        assert caught.value.llm_audited is True  # type: ignore[attr-defined]


@pytest.mark.parametrize(("exc", "code"), [
    (_HTTPError(PROVIDER_TEXT, 429), "llm_rate_limited"),
    (_HTTPError(PROVIDER_TEXT, 503), "llm_provider_busy"),
    (TimeoutError(PROVIDER_TEXT), "llm_provider_busy"),
])
async def test_chat_with_a_busy_provider_is_a_retryable_503(monkeypatch, exc, code) -> None:
    """The whole path: a fake client that fails -> the gateway retries -> the handler. It was the generic 500."""
    from app import database
    from app.config import get_settings
    from app.platform import model_gateway as mg

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-a-placeholder-0123456789")
    monkeypatch.setattr(mg, "LLM_CALL_BACKOFF_BASE_SECONDS", 0)
    monkeypatch.setattr(mg, "_build_client", lambda cfg, temperature, max_tokens: _Boom(exc))
    monkeypatch.setattr(mg, "_persist_call_log", lambda **kw: None)
    async with bellek_istemcisi() as client:
        monkeypatch.setattr(database, "session_factory", lambda: client._maker)  # the gateway's own reads (data mode, names)
        headers, org_id, _ = await kullanici(client, "mesgul@example.com")
        job_id = await _job_with_dashboard(client, org_id)
        res = await client.post(f"/api/v1/chat/job/{job_id}", headers=headers, json=QUESTION)
    assert res.status_code == 503, res.text
    body = res.json()
    assert body["error_code"] == code and body["data"] is None
    assert int(res.headers["Retry-After"]) > 0
    assert "yeniden deneyin" in body["error"] and "Sayısal analizler etkilenmez" in body["error"]
    for leak in ("SECRET123", "CANARY", "Rate limit", "attempts"):
        assert leak not in res.text


@pytest.mark.parametrize("exc", [ValueError(PROVIDER_TEXT), TypeError(PROVIDER_TEXT), KeyError("choices")])
async def test_our_own_defect_is_not_called_a_busy_provider(monkeypatch, exc) -> None:
    """A reply we could not parse or a bug of ours is not "wait a minute": the plain RuntimeError as before."""
    from app.platform import model_gateway as mg

    async with open_world(monkeypatch, Recorder(), tenant=True):
        monkeypatch.setattr(mg, "_build_client", lambda cfg, temperature, max_tokens: _Boom(exc))
        monkeypatch.setattr(mg, "_persist_call_log", lambda **kw: None)
        with pytest.raises(RuntimeError) as caught:
            await mg.complete(task="deep_analysis", prompt="özet", max_attempts=1)
    assert type(caught.value) is RuntimeError and caught.value.llm_audited is True  # type: ignore[attr-defined]


async def test_our_own_defect_in_chat_stays_a_500_logged_as_an_error(monkeypatch, caplog) -> None:
    import logging

    from httpx import ASGITransport, AsyncClient

    from app import database
    from app.config import get_settings
    from app.main import app
    from app.platform import model_gateway as mg

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-a-placeholder-0123456789")
    monkeypatch.setattr(mg, "LLM_CALL_BACKOFF_BASE_SECONDS", 0)
    monkeypatch.setattr(mg, "_build_client", lambda cfg, temperature, max_tokens: _Boom(ValueError(PROVIDER_TEXT)))
    monkeypatch.setattr(mg, "_persist_call_log", lambda **kw: None)
    async with bellek_istemcisi() as client:
        monkeypatch.setattr(database, "session_factory", lambda: client._maker)
        headers, org_id, _ = await kullanici(client, "kusur@example.com")
        job_id = await _job_with_dashboard(client, org_id)
        transport = ASGITransport(app=app, raise_app_exceptions=False)   # what a real server answers
        with caplog.at_level(logging.ERROR, logger="app.main"):
            async with AsyncClient(transport=transport, base_url="http://test") as real:
                res = await real.post(f"/api/v1/chat/job/{job_id}", headers=headers, json=QUESTION)
    assert res.status_code == 500 and "Retry-After" not in res.headers
    assert any("UNHANDLED" in r.getMessage() for r in caplog.records)
    assert "SECRET123" not in res.text


def test_the_handler_is_registered() -> None:
    from app.main import app
    from app.platform import model_gateway

    assert model_gateway.LLMProviderBusy in app.exception_handlers
