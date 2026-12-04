"""The LLM token budget (app/platform/llm_budget.py), enforced at the Model Gateway.

What is pinned: tokens are RESERVED before the call and SETTLED after (parallel calls cannot all pass at the limit);
the day and the month roll over on the business calendar (Europe/Istanbul, app/core/clock.py: a business day starts
at 21:00 UTC); an unreachable store refuses the call (never unlimited); a used-up budget gives the same deterministic
fallback as the no-key path, with the reason in plain Turkish; one company never counts against another; the global
daily ceiling stops everyone. No test reaches a model: `_raw_chat` / the client are fakes.
"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.core import clock
from app.core.tenancy import set_current_tenant
from app.platform import llm_budget as budget
from app.platform import llm_egress as egress
from app.platform import model_gateway as mg
from app.platform.model_gateway import LLMBudgetExceeded, LLMUnavailable, complete
from tests.api_helpers import bellek_istemcisi, kullanici, ornek_rapor
from tests.test_service_unavailable import _job_with_dashboard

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


def company(org: str, guest: bool = False) -> str:
    budget._GUEST[org] = guest
    return org


async def used(org: str) -> list[int]:
    keys, *_ = await budget._plan(org)
    return await budget._MEMORY.used(keys)  # [org day, org month, global day] (+ guest pool day for a guest)


def fake_model(monkeypatch, *, tokens=(10, 10), text="ok", delay=0.0, estimated=False, calls=None):
    async def raw(cfg, system_prompt, prompt, **_k):
        if calls is not None:
            calls.append(prompt)
        if estimated:
            egress.current_tally().flags.add("usage_estimated")
        await asyncio.sleep(delay)
        return text, None, tokens[0], tokens[1]

    monkeypatch.setattr(mg, "_raw_chat", raw)


def at(*ymdhm: int) -> datetime:
    return datetime(*ymdhm, tzinfo=UTC)


# ── reserve before, settle after ─────────────────────────────────────────────

async def test_parallel_calls_cannot_all_pass_at_the_limit(monkeypatch, limits):
    org = company("org-race")
    amount = budget.estimate_tokens(mg._DEFAULT_SYSTEM_PROMPT, "x") + 1000
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", amount * 4 + amount // 2)  # room for exactly 4
    fake_model(monkeypatch, delay=0.2)  # every call is still in flight while the others reserve

    results = await asyncio.gather(
        *[complete(task="short_narrative", prompt="x", org_id=org, max_tokens=1000) for _ in range(20)],
        return_exceptions=True,
    )

    ok = [r for r in results if not isinstance(r, Exception)]
    denied = [r for r in results if isinstance(r, LLMBudgetExceeded)]
    assert len(ok) == 4 and len(denied) == 16 and all(r.reason == "org_daily" for r in denied)
    # settled: what remains counted is what the 4 calls used (10 + 10 each), not their reservations
    assert (await used(org))[:2] == [80, 80]


async def test_provider_usage_is_counted_and_an_estimate_is_marked(monkeypatch):
    org = company("org-usage")
    fake_model(monkeypatch, tokens=(300, 120))
    res = await complete(task="short_narrative", prompt="x", org_id=org)
    assert res.usage_estimated is False and (await used(org))[0] == 420  # prompt + completion as reported

    org2 = company("org-est")
    fake_model(monkeypatch, tokens=(1, 1), text="a" * 300, estimated=True)  # the response had no usage
    res = await complete(task="short_narrative", prompt="x", org_id=org2)
    expected = budget.estimate_tokens(mg._DEFAULT_SYSTEM_PROMPT, "x") + 100  # chars / 3: conservative
    assert res.usage_estimated is True and (await used(org2))[0] == expected


async def test_a_call_that_never_left_is_released_and_a_failed_one_pays_its_prompt(monkeypatch):
    org = company("org-fail")

    async def no_key(*_a, **_k):
        raise LLMUnavailable("placeholder")

    monkeypatch.setattr(mg, "_raw_chat", no_key)
    with pytest.raises(LLMUnavailable):
        await complete(task="short_narrative", prompt="x", org_id=org)
    assert (await used(org))[0] == 0  # nothing was sent: the whole reservation is back

    async def boom(*_a, **_k):
        raise RuntimeError("provider 500")

    monkeypatch.setattr(mg, "_raw_chat", boom)
    with pytest.raises(RuntimeError):
        await complete(task="short_narrative", prompt="x", org_id=org, max_attempts=1)
    assert (await used(org))[0] == budget.estimate_tokens(mg._DEFAULT_SYSTEM_PROMPT, "x")  # prompt side only


async def test_the_limit_is_exact_and_a_denied_call_adds_nothing(monkeypatch, limits):
    org = company("org-exact")
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 1000)
    first = await budget.reserve(org, 0, 600)
    with pytest.raises(budget.BudgetDenied) as err:
        await budget.reserve(org, 0, 600)
    assert err.value.reason == "org_daily" and (await used(org))[0] == 600
    await first.release()
    await budget.reserve(org, 0, 600)  # released room is usable again


# ── calendar ─────────────────────────────────────────────────────────────────

async def test_the_day_rolls_over_at_business_midnight_not_utc_midnight(monkeypatch, limits):
    org = company("org-day")
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 1000)
    with clock.pinned(at(2026, 11, 25, 20, 30), tick=False):  # 23:30 in Istanbul, 25 Nov
        await budget.reserve(org, 0, 900)
        with pytest.raises(budget.BudgetDenied):
            await budget.reserve(org, 0, 900)
    with clock.pinned(at(2026, 11, 25, 21, 30), tick=False):  # 00:30 on 26 Nov in Istanbul, still 25 Nov in UTC
        await budget.reserve(org, 0, 900)
    with clock.pinned(at(2026, 11, 26, 20, 59), tick=False):  # 23:59 on 26 Nov: the same business day
        with pytest.raises(budget.BudgetDenied):
            await budget.reserve(org, 0, 900)


async def test_the_month_rolls_over_at_business_midnight_of_the_first(monkeypatch, limits):
    org = company("org-month")
    monkeypatch.setattr(limits, "llm_budget_org_monthly_tokens", 1000)
    with clock.pinned(at(2026, 11, 30, 20, 30), tick=False):  # 23:30 on 30 Nov in Istanbul
        await budget.reserve(org, 0, 900)
    with clock.pinned(at(2026, 11, 24, 10, 0), tick=False):  # earlier in the same month: still used up
        with pytest.raises(budget.BudgetDenied) as err:
            await budget.reserve(org, 0, 900)
    assert err.value.reason == "org_monthly"
    with clock.pinned(at(2026, 11, 30, 21, 30), tick=False):  # 00:30 on 1 Dec in Istanbul, still 30 Nov in UTC
        await budget.reserve(org, 0, 900)


# ── the store ────────────────────────────────────────────────────────────────

class _DeadRedis:
    async def eval(self, *_a, **_k):
        raise ConnectionError("redis is down")

    async def mget(self, *_a, **_k):
        raise ConnectionError("redis is down")


@pytest.mark.parametrize("client", ["unreachable", "failing"])
async def test_a_store_that_is_down_refuses_the_ai_step_never_unlimited(monkeypatch, client):
    org = company("org-down")
    calls: list[str] = []
    fake_model(monkeypatch, calls=calls)
    monkeypatch.setattr(budget, "redis_enabled", lambda: True)  # Redis is expected here
    monkeypatch.setattr(budget, "mark_unavailable", lambda *_a, **_k: None)

    async def get_redis():
        return None if client == "unreachable" else _DeadRedis()

    monkeypatch.setattr(budget, "get_redis", get_redis)
    with pytest.raises(LLMBudgetExceeded) as err:
        await complete(task="short_narrative", prompt="x", org_id=org)
    assert err.value.reason == "store_unavailable" and isinstance(err.value, LLMUnavailable) and calls == []
    with pytest.raises(LLMBudgetExceeded):  # the look-ahead of a streaming endpoint fails closed too
        await mg.ensure_llm_budget(org)


@pytest.mark.skipif(not os.environ.get("REDIS_URL"), reason="needs a Redis (the CI backend job has one)")
async def test_the_redis_script_is_atomic_across_connections():
    import redis.asyncio as aioredis

    client = aioredis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    try:
        await client.ping()
    except Exception:
        pytest.skip("Redis is not reachable")
    tag = f"llmb:test:{uuid.uuid4()}"
    keys = [f"{tag}:org-d", f"{tag}:org-m", f"{tag}:all-d"]
    stores = [budget.RedisStore(aioredis.from_url(os.environ["REDIS_URL"], decode_responses=True)) for _ in range(4)]
    try:
        verdicts = await asyncio.gather(*[stores[i % 4].reserve(keys, [1000, 5000, 5000], 300) for i in range(12)])
        assert sorted(verdicts) == [0, 0, 0] + [1] * 9  # room for exactly 3 of 12 parallel reservations
        assert await stores[0].used(keys) == [900, 900, 900]
        await stores[1].adjust(keys, -300)
        assert await stores[0].used(keys) == [600, 600, 600]
        assert await stores[0].reserve(keys, [1000, 5000, 600], 1) == 3  # the global ceiling is its own verdict
        await stores[0].adjust([f"{tag}:missing"], -5)
        assert await client.exists(f"{tag}:missing") == 0  # settling a key that expired never creates one
        assert 0 < await client.ttl(keys[0]) <= 3 * 86400
    finally:
        await client.delete(*keys)
        await client.aclose()
        for s in stores:
            await s.client.aclose()


# ── who counts against whom ──────────────────────────────────────────────────

async def test_one_companys_usage_never_affects_another(monkeypatch, limits):
    a, b = company("org-a"), company("org-b")
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 1000)
    await budget.reserve(a, 0, 900)
    with pytest.raises(budget.BudgetDenied):
        await budget.reserve(a, 0, 900)
    await budget.reserve(b, 0, 900)  # b is untouched by a's exhaustion
    assert (await used(a))[0] == 900 and (await used(b))[0] == 900


async def test_a_guest_workspace_has_the_lower_limit(monkeypatch, limits):
    monkeypatch.setattr(limits, "llm_budget_guest_daily_tokens", 1000)
    guest, real = company("org-guest", guest=True), company("org-real")
    await budget.reserve(guest, 0, 900)
    with pytest.raises(budget.BudgetDenied) as err:
        await budget.reserve(guest, 0, 900)
    assert err.value.reason == "org_daily"
    await budget.reserve(real, 0, 900)
    await budget.reserve(real, 0, 900)  # the company limit is the generous one


async def test_a_call_without_a_company_is_still_metered_on_the_guest_limit(monkeypatch, limits):
    monkeypatch.setattr(limits, "llm_budget_guest_daily_tokens", 1000)
    await budget.reserve(None, 0, 900)
    with pytest.raises(budget.BudgetDenied):
        await budget.reserve(None, 0, 900)


async def test_the_global_ceiling_stops_every_company(monkeypatch, limits):
    a, b = company("org-g1"), company("org-g2")
    monkeypatch.setattr(limits, "llm_budget_global_daily_tokens", 2000)
    await budget.reserve(a, 0, 1500)
    with pytest.raises(budget.BudgetDenied) as err:
        await budget.reserve(b, 0, 1500)  # b is far below its own limits
    assert err.value.reason == "global_daily"
    assert await used(b) == [0, 0, 1500]  # a denied call added nothing to b's counters


# ── what the caller sees: the no-key fallback, with a reason ─────────────────

async def exhaust(org: str, monkeypatch, limits) -> None:
    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 1000)
    await budget.reserve(org, 0, 1000)


async def test_an_exhausted_budget_never_reaches_the_model(monkeypatch, limits):
    org = company("org-none")
    calls: list[str] = []
    fake_model(monkeypatch, calls=calls)
    await exhaust(org, monkeypatch, limits)
    with pytest.raises(LLMBudgetExceeded) as err:
        await complete(task="short_narrative", prompt="x", org_id=org)
    assert calls == [] and "bugünkü yapay zekâ kotası doldu" in err.value.note
    assert err.value.reason_tr == "bugünkü yapay zekâ kotası doldu"


async def test_a_narrative_falls_back_to_its_template_and_says_why(monkeypatch, limits):
    from app.agents.anomaly_agent import _generate_anomaly_narrative

    org = company("org-narr")
    calls: list[str] = []
    fake_model(monkeypatch, calls=calls)
    await exhaust(org, monkeypatch, limits)
    set_current_tenant(org)
    text = await _generate_anomaly_narrative([{"severity": "high", "title": "x", "description": "y"}], None)
    assert calls == [] and text.startswith("Yapay zekâ adımı atlandı (bugünkü yapay zekâ kotası doldu)")
    assert "anomali" in text  # the deterministic template follows the note


async def test_a_structured_narrative_falls_back_to_its_template_and_says_why(monkeypatch, limits):
    from app.services.llm_structured import _pnl_narrative_template, get_pnl_narrative

    org = company("org-struct")
    calls: list[str] = []
    fake_model(monkeypatch, calls=calls)
    await exhaust(org, monkeypatch, limits)
    set_current_tenant(org)
    pnl = {"revenue": 1_000_000, "net_income": 200_000, "net_margin": 0.2, "gross_margin": 0.4, "ebitda_margin": 0.25}
    out = await get_pnl_narrative(pnl, SimpleNamespace(openai_api_key="sk-test-not-real"))
    template = _pnl_narrative_template(pnl)
    assert calls == []
    assert out.summary == f"{budget.NOTES['org_daily']}\n{template.summary}" and out.highlights == template.highlights


async def test_chat_answers_what_the_stored_analysis_settles_and_503s_the_rest(monkeypatch, limits):
    monkeypatch.setattr(get_settings(), "openai_api_key", "sk-test-not-real")
    calls: list[str] = []
    fake_model(monkeypatch, calls=calls)
    async with bellek_istemcisi() as client:
        headers, org_id, _ = await kullanici(client, "kota@example.com")
        job_id = await _job_with_dashboard(client, org_id)
        company(org_id)
        await exhaust(org_id, monkeypatch, limits)
        settled = await client.post(f"/api/v1/chat/job/{job_id}", headers=headers, json={"question": "Toplam gelirim ne kadar?"})
        open_q = await client.post(f"/api/v1/chat/job/{job_id}", headers=headers,
                                   json={"question": "Bu yıl hangi pazara açılmalıyız, neden?"})
        streamed = await client.post(f"/api/v1/chat/job/{job_id}", headers=headers,
                                     json={"question": "Hangi pazara açılalım?", "stream": True})
    assert settled.status_code == 200 and settled.json()["data"]["source"] == "stored_analysis"
    for res in (open_q, streamed):  # a clean, reasoned 503 (as with no key), never a 500 or a broken stream
        assert res.status_code == 503, res.text
        body = res.json()
        assert body["error_code"] == "llm_budget_exceeded" and "bugünkü yapay zekâ kotası doldu" in body["error"]
    assert calls == [] and ornek_rapor()  # the model was never called


# ── streaming ────────────────────────────────────────────────────────────────

class _Sess:
    def outbound(self, system, prompt, history):
        return system, prompt, history

    def sent(self, *_a):
        pass

    def stream_restorer(self):
        return None


class _Client:
    async def astream(self, _messages):
        for piece in ("bir ", "iki"):
            yield SimpleNamespace(content=piece)


async def test_a_stream_reserves_before_it_starts_and_settles_to_an_estimate(monkeypatch, limits):
    org = company("org-stream")
    monkeypatch.setattr(mg, "_build_client", lambda *_a, **_k: _Client())

    async def open_egress(*_a, **_k):
        return _Sess()

    monkeypatch.setattr(mg, "_open_egress", open_egress)
    pieces = [p async for p in mg.stream(task="quick_analysis", prompt="x", org_id=org, max_tokens=500)]
    assert "".join(pieces) == "bir iki"
    assert (await used(org))[0] == budget.estimate_tokens(mg._DEFAULT_SYSTEM_PROMPT, "x") + budget.estimate_tokens("bir iki")

    monkeypatch.setattr(limits, "llm_budget_org_daily_tokens", 100)  # less than one more reservation
    with pytest.raises(LLMBudgetExceeded):  # before the first chunk, so an endpoint can still answer cleanly
        async for _ in mg.stream(task="quick_analysis", prompt="x", org_id=org, max_tokens=500):
            pytest.fail("a chunk was produced past the budget")
