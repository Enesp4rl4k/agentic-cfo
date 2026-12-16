"""Token counting never reaches for the network, and never raises at the user.

tiktoken downloads its vocabulary on first use. With the AI off (the default) nothing may touch it; with the AI on the
vocabulary comes from the file baked into the image, and any failure to load it falls back to the estimate with one
warning. The network is made to raise (and to record the attempt) in every test below.
"""
from __future__ import annotations

import inspect
import logging
import socket
from types import SimpleNamespace

import pytest

from app.agents.pnl_agent import _generate_cfo_narrative
from app.services import token_count
from app.services.context_builder import ContextBuilder

LONG = "x" * 4000  # 1000 tokens by the estimate


class NetworkTouched(AssertionError):
    pass


@pytest.fixture
def network(monkeypatch):
    """Every way out of the process raises, and each attempt is recorded."""
    attempts: list[str] = []

    def refuse(name):
        def _raise(*args, **kwargs):
            attempts.append(name)
            raise ConnectionError(f"network refused in test: {name}")
        return _raise

    real_connect = socket.socket.connect
    refuse_connect = refuse("socket.connect")

    def connect(sock, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return real_connect(sock, address)   # the event loop's own wake-up pipe, not a way out
        return refuse_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", refuse("getaddrinfo"))
    import requests

    monkeypatch.setattr(requests.Session, "request", refuse("requests"))
    return attempts


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(token_count, "_state", {"tried": False, "encoder": None})


@pytest.fixture
def tiktoken_spy(monkeypatch):
    import tiktoken

    calls: list[str] = []

    def spy(name, *a, **k):
        calls.append(name)
        raise NetworkTouched("tiktoken.get_encoding was called")

    monkeypatch.setattr(tiktoken, "get_encoding", spy)
    return calls


def _ai(monkeypatch, *, on: bool):
    monkeypatch.setattr(token_count, "ai_may_run", lambda: on)


# ── AI off: the tokenizer is not touched ──────────────────────────────────────

def test_default_settings_mean_ai_off():
    assert token_count.ai_may_run() is False


def test_ai_off_counts_by_estimate_without_touching_tiktoken(monkeypatch, network, tiktoken_spy):
    _ai(monkeypatch, on=False)
    assert token_count.count_tokens(LONG) == 1000
    assert tiktoken_spy == []


def test_ai_off_context_builder_never_touches_tiktoken_or_the_network(network, tiktoken_spy):
    result = ContextBuilder(budget=4096)._assemble([("a", LONG), ("b", LONG)])
    assert result.token_count == 2000
    assert tiktoken_spy == []
    assert network == []


async def test_ai_off_the_pnl_narrative_path_never_touches_tiktoken(network, tiktoken_spy):
    pnl = {"computed": True, "revenue": 100_000, "net_income": 10_000, "currency": "TRY", "opex": {}}
    state = {"transactions": [], "pnl": pnl}
    settings = SimpleNamespace(openai_api_key="", llm_data_mode="off", llm_org_may_relax=False)
    text = await _generate_cfo_narrative(pnl, settings, state=state)
    assert isinstance(text, str)
    assert tiktoken_spy == []
    assert network == []


@pytest.mark.parametrize("key,mode,relax,expected", [
    ("", "masked", False, False),                      # no key: the narrative template runs, no model
    ("llm-placeholder-ci", "raw", False, False),
    ("sk-live-realistic-looking-1234", "off", False, False),
    ("sk-live-realistic-looking-1234", "masked", False, True),
    ("sk-live-realistic-looking-1234", "off", True, True),   # an owner may relax what the operator set to off
])
def test_the_gate_follows_key_and_mode(monkeypatch, key, mode, relax, expected):
    settings = SimpleNamespace(openai_api_key=key, llm_data_mode=mode, llm_org_may_relax=relax)
    monkeypatch.setattr(token_count, "get_settings", lambda: settings)
    assert token_count.ai_may_run() is expected


# ── AI on: baked file, or the estimate with one warning ───────────────────────

def test_ai_on_without_the_file_falls_back_once_and_does_not_call_out(monkeypatch, tmp_path, network, tiktoken_spy, caplog):
    _ai(monkeypatch, on=True)
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))  # empty: nothing baked
    with caplog.at_level(logging.DEBUG, logger="app.services.token_count"):
        counts = [token_count.count_tokens(LONG) for _ in range(3)]
    assert counts == [1000, 1000, 1000]
    assert tiktoken_spy == []       # not even asked: a missing file can never become a download
    assert network == []
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "estimate" in warnings[0].getMessage()


def test_ai_on_with_caching_switched_off_does_not_download(monkeypatch, network, tiktoken_spy):
    _ai(monkeypatch, on=True)
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", "")
    assert token_count.count_tokens(LONG) == 1000
    assert tiktoken_spy == []
    assert network == []


def test_ai_on_with_a_corrupt_file_that_tiktoken_then_tries_to_refetch_falls_back(monkeypatch, tmp_path, network, caplog):
    _ai(monkeypatch, on=True)
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    (tmp_path / _cache_key()).write_bytes(b"not the vocabulary")
    with caplog.at_level(logging.WARNING, logger="app.services.token_count"):
        assert token_count.count_tokens(LONG) == 1000   # tiktoken's refetch hits the refusing network
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1
    assert network, "the corrupt-file case is the one that reaches for the network: it was refused and survived"


def test_ai_on_with_the_baked_file_uses_the_exact_encoder(monkeypatch, tmp_path, network):
    _ai(monkeypatch, on=True)
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    (tmp_path / _cache_key()).write_bytes(b"baked")
    import tiktoken

    seen = {}

    class Fake:
        def encode(self, text, **kwargs):
            seen["kwargs"] = kwargs
            return [0] * 7

    def get_encoding(name):
        seen["name"] = name
        return Fake()

    monkeypatch.setattr(tiktoken, "get_encoding", get_encoding)
    assert token_count.count_tokens(LONG) == 7
    assert seen["name"] == "cl100k_base"
    assert seen["kwargs"] == {"disallowed_special": ()}   # text with "<|endoftext|>" in it is counted, not refused
    assert network == []


def _cache_key() -> str:
    return token_count.vocab_cache_file().rsplit("\\", 1)[-1].rsplit("/", 1)[-1]


# ── The pinned name and the cache key are the ones tiktoken really uses ───────

def test_the_pinned_url_is_the_one_tiktoken_fetches_for_the_pinned_encoding():
    from tiktoken_ext import openai_public

    assert token_count.ENCODING_NAME == "cl100k_base"
    assert token_count.VOCAB_URL in inspect.getsource(openai_public.cl100k_base)


def test_the_cache_file_name_is_the_one_tiktoken_writes(monkeypatch, tmp_path):
    import tiktoken.load

    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(tiktoken.load, "read_file", lambda url: b"vocabulary")
    tiktoken.load.read_file_cached(token_count.VOCAB_URL)
    written = [p.name for p in tmp_path.iterdir()]
    assert written == [_cache_key()]


def test_the_dockerfile_fetches_the_pinned_encoding_into_the_cache_dir_the_runner_sets():
    from pathlib import Path

    text = (Path(__file__).resolve().parent.parent / "Dockerfile").read_text(encoding="utf-8")
    assert f"tiktoken.get_encoding('{token_count.ENCODING_NAME}')" in text
    assert text.count("TIKTOKEN_CACHE_DIR=/opt/tiktoken") >= 2   # builder (fetch) and runner (read)
    assert "COPY --from=builder /opt/tiktoken /opt/tiktoken" in text
