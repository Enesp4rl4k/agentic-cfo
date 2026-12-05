"""The token budget at the edge of a streaming chat endpoint.

Two parts. `precheck` asks BEFORE the stream starts (so a refusal is a clean answer, not a 200 that then breaks) and
asks for exactly what the gateway will reserve (`llm_budget.reservation_amount`: the prompt as far as the endpoint knows
it plus the stream's output allowance). `with_budget_notice` covers what is left: a stream the gateway still refuses
(the real prompt is larger than the endpoint could see) ends with one plain Turkish line instead of breaking silently.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.agents.chat_agent import STREAM_MAX_TOKENS
from app.platform import llm_budget
from app.platform.model_gateway import LLMBudgetExceeded, ensure_llm_budget

logger = logging.getLogger(__name__)

LENGTH_NOTE_TR = "Yanıt, modelin uzunluk sınırına ulaştığı için yarıda kesildi."  # one SSE line, shown and never stored
FILTER_NOTE_TR = "Yanıt, sağlayıcının içerik filtresi nedeniyle yarıda kesildi."
OTHER_CUT_NOTE_TR = "Yanıt tamamlanmadan sona erdi."
_COMPLETE_REASONS = frozenset({"stop", "tool_calls", "function_call", "end_turn", "stop_sequence"})
_PENDING: set[asyncio.Task[None]] = set()   # strong references: a store that outlives a cancelled stream must not be collected


def cut_note(finish_reasons: list[str]) -> str | None:
    """The one-line note for a stream the provider ended without finishing the answer (None: it finished)."""
    cut = [r for r in finish_reasons if r not in _COMPLETE_REASONS]
    if not cut:
        return None
    return LENGTH_NOTE_TR if "length" in cut else FILTER_NOTE_TR if "content_filter" in cut else OTHER_CUT_NOTE_TR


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


class StreamTurn:
    """One streamed chat turn: sends the chunks as SSE lines and remembers the exchange exactly once, however it ends.

    The question is always stored; the answer only if the model wrote any, marked incomplete when something cut it (the
    budget, the model's length limit, a provider error, a client that went away). The notes are shown, never stored.
    An error or a cancellation propagates unchanged; a failing store is logged and never hides it."""

    def __init__(self, memory: Any, user_id: str, session_id: str, question: str, metadata: dict[str, Any]) -> None:
        self.memory, self.user_id, self.session_id, self.question, self.metadata = memory, user_id, session_id, question, metadata
        self.finish_reasons: list[str] = []   # handed to the model stream, which reports why it stopped
        self._answer: list[str] = []
        self._notes: list[str] = []
        self._broken = False

    async def sse(self, chunks: AsyncIterator[str]) -> AsyncIterator[str]:
        try:
            async for chunk in with_budget_notice(chunks, self._notes):
                if not (self._notes and chunk is self._notes[-1]):
                    self._answer.append(chunk)
                yield f"data: {chunk}\n\n"
            if note := cut_note(self.finish_reasons):
                self._notes.append(note)
                yield f"data: {note}\n\n"
        except BaseException:   # re-raised below: only marks the answer cut (CancelledError and GeneratorExit included)
            self._broken = True
            raise
        finally:
            await self._remember_surviving_cancel()
        yield "data: [DONE]\n\n"

    async def _remember_surviving_cancel(self) -> None:
        """Store in a task of its own: a client that went away cancels the stream's scope, and a cancelled scope cancels
        every await inside it (the store's first real round trip too), which would lose the turn. The cancellation
        still propagates afterwards."""
        task = asyncio.ensure_future(self._remember())
        _PENDING.add(task)
        task.add_done_callback(_PENDING.discard)
        await asyncio.shield(task)

    async def _remember(self) -> None:
        answer = "".join(self._answer)
        try:
            await self.memory.append_turn(
                user_id=self.user_id, session_id=self.session_id, user_message=self.question,
                assistant_message=answer or None, incomplete=bool(self._notes) or self._broken, metadata=self.metadata,
            )
        except Exception:
            logger.warning("chat memory: the stream's turn was not stored", exc_info=True)  # never fail a response for memory
