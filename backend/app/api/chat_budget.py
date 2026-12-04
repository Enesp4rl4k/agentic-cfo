"""The token budget at the edge of a streaming chat endpoint.

Two parts. `precheck` asks BEFORE the stream starts (so a refusal is a clean answer, not a 200 that then breaks) and
asks for exactly what the gateway will reserve (`llm_budget.reservation_amount`: the prompt as far as the endpoint knows
it plus the stream's output allowance). `with_budget_notice` covers what is left: a stream the gateway still refuses
(the real prompt is larger than the endpoint could see) ends with one plain Turkish line instead of breaking silently.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from app.agents.chat_agent import STREAM_MAX_TOKENS
from app.platform import llm_budget
from app.platform.model_gateway import LLMBudgetExceeded, ensure_llm_budget


async def precheck(org_id: str | None, *prompt_parts: Any) -> None:
    """Raise `LLMBudgetExceeded` if the stream's reservation would not fit (`prompt_parts`: question, history, ...)."""
    await ensure_llm_budget(org_id, llm_budget.estimate_tokens(*prompt_parts), STREAM_MAX_TOKENS)


async def with_budget_notice(chunks: AsyncIterator[str], notices: list[str] | None = None) -> AsyncIterator[str]:
    """Pass the chunks through; a budget refusal after the headers went out becomes a final one-line Turkish chunk.

    The note is for the reader, not model output: a caller that persists the answer passes `notices` and gets the note
    appended there, so it can keep the note out of what it stores (later turns must not read it as the assistant's answer)."""
    try:
        async for chunk in chunks:
            yield chunk
    except LLMBudgetExceeded as exc:
        note = llm_budget.skip_note_tr(exc.reason)
        if notices is not None:
            notices.append(note)
        yield note
