"""A cut or empty chat stream is remembered honestly: the user's message once, the partial answer marked incomplete,
and no fabricated assistant turn (note-1/note-2 of the PR #179 review)."""
from __future__ import annotations

import pytest

from app.config import get_settings
from app.platform.model_gateway import LLMBudgetExceeded
from tests.api_helpers import bellek_istemcisi, kullanici

Q = "Strateji nedir?"


@pytest.fixture
def memory(monkeypatch):
    from app.services import conversation_memory as mem

    async def no_redis():          # never the module-global cached Redis client (CI has one): read the in-process store
        return None

    monkeypatch.setattr(mem, "_get_redis", no_redis)
    mem._fallback_store.clear()
    yield mem
    mem._fallback_store.clear()


def _turns(mem):
    return [t for turns in mem._fallback_store.values() for t in turns]


async def _ask(monkeypatch, partial, email, *, raises=True):
    import app.agents.chat_agent as ca

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")

    async def stream(*_a, **_k):
        if partial:
            yield partial
        if raises:
            raise LLMBudgetExceeded("org_daily")

    monkeypatch.setattr(ca, "stream_chat_with_cfo", stream)
    async with bellek_istemcisi() as client:
        headers, _org, _ = await kullanici(client, email)
        res = await client.post("/api/v1/chat/agent", headers=headers,
                                json={"question": Q, "stream": True, "session_id": "s-inc"})
    assert res.status_code == 200
    return res


async def test_a_cut_partial_answer_is_stored_marked_incomplete(monkeypatch, memory):
    await _ask(monkeypatch, "Önce bir şey. ", "inc-partial@example.com")
    turns = _turns(memory)
    assert [(t["role"], t["content"]) for t in turns] == [("user", Q), ("assistant", "Önce bir şey. ")]
    assert turns[1]["metadata"].get("incomplete") is True and not turns[0]["metadata"].get("incomplete")


async def test_no_model_output_stores_the_user_message_once_and_no_assistant_turn(monkeypatch, memory):
    await _ask(monkeypatch, "", "inc-empty@example.com")
    assert [(t["role"], t["content"]) for t in _turns(memory)] == [("user", Q)]


async def test_a_complete_answer_is_stored_once_and_not_marked(monkeypatch, memory):
    await _ask(monkeypatch, "Tam cevap.", "inc-full@example.com", raises=False)
    turns = _turns(memory)
    assert [(t["role"], t["content"]) for t in turns] == [("user", Q), ("assistant", "Tam cevap.")]
    assert not turns[1]["metadata"].get("incomplete")


async def test_history_shows_the_incompleteness_and_old_records_still_load(memory):
    from app.services.conversation_memory import ConversationMemoryService, ConversationTurn

    svc = ConversationMemoryService()
    await svc.append_turn("u", "s", "soru", "yarım cüm", incomplete=True)
    await svc.append_turn("u", "s", "soru2", None)
    memory._fallback_store["conv:u:legacy"] = [{"role": "assistant", "content": "eski"}]   # stored before the flag existed
    turns = await svc.load("u", "s")
    assert [t.role for t in turns] == ["user", "assistant", "user"]
    shown = turns[1].to_llm_message()["content"]
    assert shown.startswith("yarım cüm") and shown != "yarım cüm"       # the partial text kept, the cut made visible
    assert turns[0].to_llm_message()["content"] == "soru"
    legacy = (await svc.load("u", "legacy"))[0]
    assert legacy.to_llm_message() == {"role": "assistant", "content": "eski"} and isinstance(legacy, ConversationTurn)
