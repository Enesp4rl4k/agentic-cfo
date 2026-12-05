"""The two real cuts of a chat stream are remembered honestly (follow-up to PR #180's review): a reply the model's
length limit ended is stored marked incomplete and the reader is told; a stream that fails or is dropped mid-way stores
the user's message once and whatever was already written, marked incomplete. The error itself still propagates."""
from __future__ import annotations

import asyncio

import pytest

from app.config import get_settings
from app.platform import model_gateway as mg
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_chat_incomplete_memory import Q, _turns
from tests.test_llm_budget_edges import fake_stream_client


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    """Generous token limits, an empty ledger, no database: only the stream's own behaviour is under test."""
    s = get_settings()
    for name in ("org_daily", "org_monthly", "guest_daily", "guest_monthly", "global_daily", "guest_pool_daily"):
        monkeypatch.setattr(s, f"llm_budget_{name}_tokens", 10_000_000)
    monkeypatch.setattr(mg, "_persist_call_log", lambda **_: None)
    mg.reset_ledger()
    yield
    mg.reset_ledger()


@pytest.fixture
def memory(monkeypatch):
    from app.services import conversation_memory as mem

    async def no_redis():          # never the module-global cached Redis client: read the in-process store
        return None

    monkeypatch.setattr(mem, "_get_redis", no_redis)
    mem._fallback_store.clear()
    yield mem
    mem._fallback_store.clear()


async def _post(monkeypatch, stream, email):
    import app.agents.chat_agent as ca

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")
    monkeypatch.setattr(ca, "stream_chat_with_cfo", stream)
    async with bellek_istemcisi() as client:
        headers, _org, _ = await kullanici(client, email)
        return await client.post("/api/v1/chat/agent", headers=headers,
                                 json={"question": Q, "stream": True, "session_id": "s-cut"})


# ── 1. the model's length limit ──────────────────────────────────────────────

async def test_the_gateway_reports_the_finish_reason_of_a_stream(monkeypatch):
    fake_stream_client(monkeypatch)

    class Chunk:
        def __init__(self, content, reason=None):
            self.content, self.response_metadata = content, ({"finish_reason": reason} if reason else {})

    class Llm:
        async def astream(self, _messages):
            yield Chunk("yarım ")
            yield Chunk("kaldı", "length")
            yield Chunk("")          # the usage chunk after the last one carries no reason

    monkeypatch.setattr(mg, "_build_client", lambda *_a, **_k: Llm())
    reasons: list[str] = []
    out = [c async for c in mg.stream(task="deep_analysis", prompt="p", finish_reasons=reasons)]
    assert "".join(out) == "yarım kaldı" and reasons == ["length"]


async def test_an_answer_the_length_limit_cut_is_stored_incomplete_and_the_reader_is_told(monkeypatch, memory):
    async def stream(*_a, finish_reasons=None, **_k):
        yield "Uzun cevabın başı. "
        finish_reasons.append("length")

    from app.api.chat_budget import LENGTH_NOTE_TR

    res = await _post(monkeypatch, stream, "cut-length@example.com")
    turns = _turns(memory)
    assert [(t["role"], t["content"]) for t in turns] == [("user", Q), ("assistant", "Uzun cevabın başı. ")]
    assert turns[1]["metadata"].get("incomplete") is True          # the note is shown, never stored as the answer
    assert f"data: {LENGTH_NOTE_TR}\n\n" in res.text and res.text.endswith("data: [DONE]\n\n")
    assert LENGTH_NOTE_TR not in turns[1]["content"]


async def test_a_stream_that_ended_normally_is_not_marked(monkeypatch, memory):
    async def stream(*_a, finish_reasons=None, **_k):
        yield "Tam."
        finish_reasons.append("stop")

    from app.api.chat_budget import LENGTH_NOTE_TR

    res = await _post(monkeypatch, stream, "cut-stop@example.com")
    assert not _turns(memory)[1]["metadata"].get("incomplete") and LENGTH_NOTE_TR not in res.text


# ── 2. a failure or a dropped client in the middle ───────────────────────────

async def test_endpoint_provider_error_mid_stream_keeps_the_question_and_the_partial(monkeypatch, memory):
    async def stream(*_a, **_k):
        yield "Yarım kalan "
        raise RuntimeError("provider down")

    try:
        await _post(monkeypatch, stream, "cut-error@example.com")
    except RuntimeError:
        pass            # the error reaches the client as a broken stream, exactly as before
    turns = _turns(memory)
    assert [(t["role"], t["content"]) for t in turns] == [("user", Q), ("assistant", "Yarım kalan ")]
    assert turns[1]["metadata"].get("incomplete") is True

class _Boom(RuntimeError):
    pass


def _turn(memory_, svc=None):
    from app.api.chat_budget import StreamTurn
    from app.services.conversation_memory import ConversationMemoryService

    return StreamTurn(svc or ConversationMemoryService(), "u-cut", "s-cut", Q, {"agent_filter": "all"})


async def test_a_provider_error_after_some_text_stores_the_user_once_and_the_partial_incomplete(memory):
    async def stream(**_k):
        yield "Birkaç kelime "
        raise _Boom("provider")

    turn, got = _turn(memory), []
    with pytest.raises(_Boom):
        async for sse in turn.sse(stream()):
            got.append(sse)
    assert got == ["data: Birkaç kelime \n\n"]
    turns = _turns(memory)
    assert [(t["role"], t["content"]) for t in turns] == [("user", Q), ("assistant", "Birkaç kelime ")]
    assert turns[1]["metadata"].get("incomplete") is True


async def test_an_error_before_any_text_stores_only_the_user_message(memory):
    async def stream(**_k):
        raise _Boom("provider")
        yield ""  # pragma: no cover

    with pytest.raises(_Boom):
        async for _ in _turn(memory).sse(stream()):
            pass
    assert [(t["role"], t["content"]) for t in _turns(memory)] == [("user", Q)]


async def test_a_client_that_goes_away_stores_the_partial_and_the_cancellation_propagates(memory):
    async def stream(**_k):
        yield "Yarısı "
        await asyncio.sleep(60)
        yield "hiç gelmeyecek"

    turn = _turn(memory)

    async def consume():
        async for _ in turn.sse(stream()):
            pass

    task = asyncio.ensure_future(consume())
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    turns = _turns(memory)
    assert [(t["role"], t["content"]) for t in turns] == [("user", Q), ("assistant", "Yarısı ")]
    assert turns[1]["metadata"].get("incomplete") is True


async def test_closing_the_generator_early_stores_once(memory):
    async def stream(**_k):
        yield "a"
        yield "b"

    agen = _turn(memory).sse(stream())
    assert await agen.__anext__() == "data: a\n\n"
    await agen.aclose()
    assert [(t["role"], t["content"]) for t in _turns(memory)] == [("user", Q), ("assistant", "a")]
    assert _turns(memory)[1]["metadata"].get("incomplete") is True


async def test_a_complete_stream_stores_exactly_once(memory):
    async def stream(**_k):
        yield "Tam."

    out = [s async for s in _turn(memory).sse(stream())]
    assert out == ["data: Tam.\n\n", "data: [DONE]\n\n"]
    assert [(t["role"], t["content"]) for t in _turns(memory)] == [("user", Q), ("assistant", "Tam.")]


async def test_a_storage_failure_does_not_mask_the_original_error(memory):
    class Broken:
        async def append_turn(self, *_a, **_k):
            raise OSError("redis down")

    async def stream(**_k):
        yield "x"
        raise _Boom("provider")

    with pytest.raises(_Boom):
        async for _ in _turn(memory, Broken()).sse(stream()):
            pass
