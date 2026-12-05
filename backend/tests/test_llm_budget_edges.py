"""The edges of the LLM token budget (follow-up to PR #175's review).

Pinned here: the pre-check of a streaming endpoint tests exactly what the gateway reserves; a stream refused after its
headers ends with a plain Turkish line (not a silent break); demo guests share a ceiling of their own and can never use
up the real organisations' capacity; the query stream, the command palette and the WebSocket say that the AI step was
skipped; a retried call counts its failed attempts; the router no longer sends around the budget. No test reaches a model.
"""
from __future__ import annotations

import pytest

from app.config import get_settings
from app.core.tenancy import set_current_tenant
from app.platform import llm_budget as budget
from app.platform import model_gateway as mg
from app.platform.model_gateway import LLMBudgetExceeded, complete
from tests.api_helpers import bellek_istemcisi, kullanici
from tests.test_llm_budget import (
    _Client,
    _Sess,
    company,
    exhaust,
    fake_model,
    used,
)
from tests.test_service_unavailable import _job_with_dashboard


def fake_stream_client(monkeypatch) -> None:
    """The streaming path with a fake client and no egress session: only the budget is real."""
    monkeypatch.setattr(mg, "_build_client", lambda *_a, **_k: _Client())

    async def open_egress(*_a, **_k):
        return _Sess()

    monkeypatch.setattr(mg, "_open_egress", open_egress)


BIG = 10_000_000


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    """Generous limits unless a test lowers one; no database (every org is a non-guest company unless marked)."""
    s = get_settings()
    for name in ("org_daily", "org_monthly", "guest_daily", "guest_monthly", "global_daily", "guest_pool_daily"):
        monkeypatch.setattr(s, f"llm_budget_{name}_tokens", BIG)
    monkeypatch.setattr(mg, "_persist_call_log", lambda **_: None)
    mg.reset_ledger()
    yield s
    set_current_tenant(None)
    mg.reset_ledger()


NOTE_TR = "Yapay zekâ adımı atlandı (bugünkü yapay zekâ kotası doldu)."


# ── 1. the pre-check is the reservation ──────────────────────────────────────

@pytest.mark.parametrize("already_used", [0, 1, 800, 975, 976, 990, 1000])
@pytest.mark.parametrize("prompt_tokens", [0, 10])
async def test_the_pre_check_and_the_reservation_always_agree(monkeypatch, limits, already_used, prompt_tokens):
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 1000)
    org = company(f"org-parity-{already_used}-{prompt_tokens}")
    budget._MEMORY.counts[(await budget._plan(org))[0][0]] = already_used
    refused_by_check = refused_by_reserve = False
    try:
        await budget.check_available(org, prompt_tokens, 24)
    except budget.BudgetDenied:
        refused_by_check = True
    try:
        await budget.reserve(org, prompt_tokens, 24)
    except budget.BudgetDenied:
        refused_by_reserve = True
    assert refused_by_check == refused_by_reserve == (already_used + prompt_tokens + 24 > 1000)


def test_one_function_defines_the_amount():
    assert budget.reservation_amount(100, 1024) == 1124
    assert budget.reservation_amount(100, None) == 100 + budget.OUTPUT_RESERVE_CAP
    assert budget.reservation_amount(100, 10**6) == 100 + budget.OUTPUT_RESERVE_CAP
    assert budget.reservation_amount(0, 0) == budget.OUTPUT_RESERVE_CAP  # 0 means "no limit given": the cap


async def test_a_stream_endpoint_refuses_cleanly_when_less_than_one_reservation_is_left(monkeypatch, limits):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")
    fake_model(monkeypatch)
    async with bellek_istemcisi() as client:
        headers, org_id, _ = await kullanici(client, "kenar@example.com")
        job_id = await _job_with_dashboard(client, org_id)
        company(org_id)
        monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 1500)
        await budget.reserve(org_id, 0, 600)  # 900 left: some budget, but less than one chat reservation (1024 + prompt)
        res = await client.post(f"/api/v1/chat/job/{job_id}", headers=headers,
                                json={"question": "Hangi pazara açılalım?", "stream": True})
    assert res.status_code == 503 and res.json()["error_code"] == "llm_budget_exceeded"  # before the headers, not after


# ── 1b. a refusal after the headers is a message ─────────────────────────────

async def test_a_stream_refused_after_its_headers_ends_with_a_plain_turkish_line():
    from app.api.chat_budget import with_budget_notice

    async def chunks():
        yield "Gelir "
        raise LLMBudgetExceeded("org_daily")

    out = [c async for c in with_budget_notice(chunks())]
    assert out == ["Gelir ", NOTE_TR] and "\n" not in out[-1]

    async def other():
        yield "x"
        raise RuntimeError("provider down")

    with pytest.raises(RuntimeError):  # only the budget stop is turned into a message
        [c async for c in with_budget_notice(other())]


@pytest.mark.parametrize("path", ["job", "agent", "ceo"])
async def test_the_three_chat_streams_end_with_the_note_and_done(monkeypatch, path):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")

    async def refused(*_a, **_k):
        yield "Önce bir şey. "
        raise LLMBudgetExceeded("org_daily")

    import app.agents.chat_agent as ca

    monkeypatch.setattr(ca, "stream_chat_with_cfo", refused)
    monkeypatch.setattr(ca, "stream_chat_with_ceo", refused)
    async with bellek_istemcisi() as client:
        headers, org_id, _ = await kullanici(client, f"{path}@example.com")
        if path == "job":
            job_id = await _job_with_dashboard(client, org_id)
            res = await client.post(f"/api/v1/chat/job/{job_id}", headers=headers,
                                    json={"question": "Hangi pazara açılalım?", "stream": True})
        elif path == "ceo":
            res = await client.post("/api/v1/chat/ceo", headers=headers,
                                    json={"question": "Strateji nedir?", "stream": True, "ceo_result": {"x": 1}})
        else:
            res = await client.post("/api/v1/chat/agent", headers=headers,
                                    json={"question": "Strateji nedir?", "stream": True})
    assert res.status_code == 200, res.text
    assert f"data: {NOTE_TR}\n\n" in res.text and res.text.endswith("data: [DONE]\n\n")


@pytest.mark.parametrize(("partial", "stored"), [("", None), ("Önce bir şey. ", "Önce bir şey. ")])
async def test_the_skip_note_is_shown_but_never_remembered_as_the_assistants_answer(monkeypatch, partial, stored):
    """The note is for the reader. Remembered as an assistant turn, later questions would be answered with it as context."""
    from app.services import conversation_memory as memory

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")
    memory._fallback_store.clear()

    async def no_redis():          # the endpoint writes to Redis when a client is cached or reachable (CI): read the memory store
        return None

    monkeypatch.setattr(memory, "_get_redis", no_redis)

    async def refused(*_a, **_k):
        if partial:
            yield partial
        raise LLMBudgetExceeded("org_daily")
        yield  # pragma: no cover (an async generator)

    import app.agents.chat_agent as ca

    monkeypatch.setattr(ca, "stream_chat_with_cfo", refused)
    async with bellek_istemcisi() as client:
        headers, _org, _ = await kullanici(client, f"note-{int(bool(partial))}@example.com")
        res = await client.post("/api/v1/chat/agent", headers=headers,
                                json={"question": "Strateji nedir?", "stream": True, "session_id": "s-note"})
    assert res.status_code == 200 and f"data: {NOTE_TR}\n\n" in res.text      # the reader still sees it
    contents = [t["content"] for turns in memory._fallback_store.values() for t in turns]
    assert NOTE_TR not in contents and not any("kotası doldu" in c for c in contents)
    assert [t["content"] for turns in memory._fallback_store.values() for t in turns if t["role"] == "assistant"] == (
        [stored] if stored else [])


# ── 2. guests have a ceiling of their own ────────────────────────────────────

async def test_guests_share_one_pool_and_cannot_switch_off_the_ai_for_real_organisations(monkeypatch, limits):
    monkeypatch.setattr(limits, "llm_budget_guest_pool_daily_tokens", 1000)
    monkeypatch.setattr(limits, "llm_budget_global_daily_tokens", 5000)
    g1, g2, real = company("guest-1", True), company("guest-2", True), company("real-1")
    await budget.reserve(g1, 0, 600)
    with pytest.raises(budget.BudgetDenied) as err:
        await budget.reserve(g2, 0, 600)  # g2 is far below its own caps; the guests' combined ceiling stops it
    assert err.value.reason == "guest_pool_daily" and (await used(g2))[:2] == [0, 0]
    with pytest.raises(budget.BudgetDenied) as err:
        await budget.reserve(None, 0, 600)  # a call with no organisation is a guest too
    assert err.value.reason == "guest_pool_daily"
    await budget.reserve(real, 0, 2000)  # a real organisation is untouched by an exhausted guest pool
    await budget.reserve(real, 0, 2000)
    # the guests still count toward the global ceiling (the money cap holds), and a real company never counts as a guest
    assert (await used(real))[2] == 4600 and await budget._MEMORY.used([k for k in budget._MEMORY.counts if "guests" in k]) == [600]


async def test_the_guest_pool_default_is_well_under_the_global_ceiling():
    from app.config import Settings

    pool, ceiling = (Settings.model_fields[f"llm_budget_{n}_daily_tokens"].default for n in ("guest_pool", "global"))
    assert pool == 1_000_000 and pool * 4 <= ceiling


async def test_a_guest_stopped_by_the_pool_gets_the_pool_reason_in_plain_turkish(monkeypatch, limits):
    monkeypatch.setattr(limits, "llm_budget_guest_pool_daily_tokens", 100)
    fake_model(monkeypatch)
    with pytest.raises(LLMBudgetExceeded) as err:
        await complete(task="short_narrative", prompt="x", org_id=company("guest-p", True))
    assert err.value.reason == "guest_pool_daily" and "demo kullanımının" in err.value.reason_tr


async def test_a_guest_lookup_that_fails_with_anything_means_guest_limits(monkeypatch):
    import app.database as database

    def boom():
        raise RuntimeError("not a database error")

    monkeypatch.setattr(database, "session_factory", boom)
    assert await budget._is_guest("some-org-id") is True


# ── 3. the AI step skipped says so ───────────────────────────────────────────

def _nl_args():
    query = "Toplam gelirim ne kadar?"
    result = {"intent": "revenue", "value": 5_000_000.0, "metric_display": "Gelir", "context": {}}
    dashboard = {"pnl": {"revenue": 5_000_000.0, "net_income": 800_000.0, "net_margin": 0.16},
                 "cashflow": {"net_change": 120_000.0}}
    return query, result, dashboard


async def test_the_nl_insight_says_the_ai_step_was_skipped(monkeypatch, limits):
    from app.agents.nl_query_engine import generate_nl_insight, generate_nl_insight_stream

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")
    calls: list[str] = []
    fake_model(monkeypatch, calls=calls)
    org = company("org-nl")
    await exhaust(org, monkeypatch, limits)
    set_current_tenant(org)
    query, result, dashboard = _nl_args()
    out = await generate_nl_insight(query, result, dashboard, [], get_settings())
    assert out["answer"].startswith("Gelir: ") and out["answer"].endswith(NOTE_TR) and out["follow_ups"] == []
    fake_stream_client(monkeypatch)
    chunks = [c async for c in generate_nl_insight_stream(query, result, dashboard, get_settings())]
    assert chunks[0].startswith("Gelir: ") and chunks[0].endswith(NOTE_TR) and chunks[-1] == "\x00FOLLOW_UPS:[]"
    assert "\n" not in chunks[0] and calls == []  # one SSE line; the model was never called


async def test_another_failure_adds_no_budget_note(monkeypatch):
    from app.agents.nl_query_engine import generate_nl_insight

    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")

    async def boom(*_a, **_k):
        raise RuntimeError("provider 500")

    monkeypatch.setattr(mg, "_raw_chat", boom)
    set_current_tenant(company("org-nl-other"))
    query, result, dashboard = _nl_args()
    out = await generate_nl_insight(query, result, dashboard, [], get_settings())
    assert "Yapay zekâ adımı atlandı" not in out["answer"]


async def test_query_stream_endpoint_is_what_the_command_palette_reads_and_it_carries_the_note(monkeypatch, limits):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")
    fake_model(monkeypatch)
    fake_stream_client(monkeypatch)
    async with bellek_istemcisi() as client:
        headers, org_id, _ = await kullanici(client, "palet@example.com")
        job_id = await _job_with_dashboard(client, org_id)
        company(org_id)
        await exhaust(org_id, monkeypatch, limits)
        res = await client.post("/api/v1/query/stream", headers=headers,
                                json={"query": "Toplam gelirim ne kadar?", "job_id": job_id})
    assert res.status_code == 200 and NOTE_TR in res.text and res.text.endswith("data: [DONE]\n\n")
    assert all(line.startswith("data: ") or not line for line in res.text.split("\n"))  # the palette drops other lines


def test_the_websocket_error_is_plain_turkish_for_a_budget_stop():
    from app.api.ws_stream import _error_text

    assert _error_text(LLMBudgetExceeded("org_daily")) == NOTE_TR
    assert _error_text(LLMBudgetExceeded("store_unavailable")) == "Yapay zekâ adımı atlandı (kota doğrulanamadı)."
    assert "org_daily" not in _error_text(LLMBudgetExceeded("org_daily")) and "budget" not in _error_text(LLMBudgetExceeded("global_daily"))


# ── 5. the router sends through the gateway (and so the budget) ──────────────

async def test_the_router_is_counted_and_stopped_by_the_budget(monkeypatch, limits):
    from app.services.llm_router import LLMTaskRouter

    calls: list[str] = []
    fake_model(monkeypatch, tokens=(30, 20), calls=calls)
    org = company("org-router")
    set_current_tenant(org)
    router = LLMTaskRouter()
    cfg = mg.config_for_tier(mg.Tier.STRONG)
    text, in_tok, out_tok = await router._call_llm(cfg, "soru", "sistem")
    assert (text, in_tok, out_tok) == ("ok", 30, 20) and (await used(org))[0] == 50  # counted
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 60)  # 50 used: less than one more reservation
    with pytest.raises(RuntimeError, match="token budget"):
        await router._call_llm(cfg, "soru", "sistem")
    assert len(calls) == 1  # the second never reached the model


# ── 6. a retried call counts its failed attempts ─────────────────────────────

async def test_a_retry_after_a_timeout_counts_the_attempt_that_timed_out(monkeypatch):
    monkeypatch.setattr(mg, "LLM_CALL_BACKOFF_BASE_SECONDS", 0)
    org = company("org-retry")
    attempts = {"n": 0}

    async def flaky(cfg, system_prompt, prompt, **_k):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise TimeoutError("slow")
        return "ok", None, 40, 10

    monkeypatch.setattr(mg, "_raw_chat", flaky)
    res = await complete(task="short_narrative", prompt="x", org_id=org, max_attempts=2)
    est_in = budget.estimate_tokens(mg._DEFAULT_SYSTEM_PROMPT, "x")
    assert res.attempts == 2 and (await used(org))[0] == est_in + 50  # the timed-out prompt + the answered call

    org2 = company("org-retry-fail")

    async def always(*_a, **_k):
        raise TimeoutError("slow")

    monkeypatch.setattr(mg, "_raw_chat", always)
    with pytest.raises(RuntimeError):
        await complete(task="short_narrative", prompt="x", org_id=org2, max_attempts=2)
    assert (await used(org2))[0] == 2 * est_in  # two attempts reached the provider: two prompts


@pytest.mark.skipif(not __import__("os").environ.get("REDIS_URL"), reason="needs a Redis (the CI backend job has one)")
async def test_the_redis_script_handles_the_guest_pool_as_a_fourth_counter():
    import os
    import uuid

    import redis.asyncio as aioredis

    client = aioredis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    try:
        await client.ping()
    except Exception:
        pytest.skip("Redis is not reachable")
    tag = f"llmb:test:{uuid.uuid4()}"
    keys = [f"{tag}:d:org", f"{tag}:m:org", f"{tag}:d:all", f"{tag}:d:guests"]
    store = budget.RedisStore(client)
    try:
        limits_ = [1000, 5000, 5000, 500]
        assert await store.reserve(keys, limits_, 300) == 0
        assert await store.reserve(keys, limits_, 300) == 4  # the guests' pool is its own verdict, nothing was added
        assert await store.used(keys) == [300, 300, 300, 300]
        assert 0 < await client.ttl(keys[1]) <= 40 * 86400 and 0 < await client.ttl(keys[3]) <= 3 * 86400
    finally:
        await client.delete(*keys)
        await client.aclose()
