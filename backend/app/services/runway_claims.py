"""A model's prose may not state a runway other than the measured one.

Every prompt that carries a runway carries it as `RunwayView.text()` (a figure with its basis), and the model is told not
to contradict it (`runway_display.PROMPT_RULE`). A prompt is a request, not a guarantee: a model can still write "yaklaşık 4
ay nakit ömrü" beside a measured 21,8, or invent one where the prompt carried none. This is the check on the way out.

A *runway claim* is a number of months in a sentence that talks about the runway (nakit ömrü, nakit pisti, runway). It is
allowed when it is the measured figure of one of the views the prompt carried (to the displayed rounding) or a number that
view's own sentence prints. Any other claim is removed from the text; when a measured view exists, the service's own sentence
takes its place. Numbers are read with the same parser the grounding validator uses.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any, TypeVar

from pydantic import BaseModel

from app.services.rag.grounding_validator import extract_numeric_claims, parse_numeric_token
from app.services.runway_display import RunwayView

_TOPIC = re.compile(r"nakit\s*(?:ömr|omr|pist)|runway|\bpist(?:i|e|in)?\b|cash\s*(?:runway|life)", re.IGNORECASE)
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
_PLAIN = re.compile(r"\d+(?:[.,]\d+)?")
_TOLERANCE = 0.5  # months: a runway shown to the month ("22 ay") stands for 21,8

M = TypeVar("M", bound=BaseModel)


def runway_sentences(text: str) -> list[str]:
    return [s for s in _SENTENCES.split(text or "") if s and _TOPIC.search(s)]


def runway_claims(text: str) -> list[float]:
    """The month counts stated in sentences about the runway ("4 ay", "3,5 months"), in order."""
    claims: list[float] = []
    for sentence in runway_sentences(text):
        for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(?:ay(?:lık)?|months?)\b", sentence, re.IGNORECASE):
            value = parse_numeric_token(m.group(1))
            if value is not None:
                claims.append(value)
    return claims


def _allowed_numbers(views: Iterable[RunwayView]) -> list[float]:
    allowed: list[float] = []
    for view in views:
        if view.months is None:
            continue
        allowed.append(view.months)
        # the numbers its own sentence prints (months, but not a statement date's day or year)
        allowed.extend(v for v in (parse_numeric_token(x) for x in _PLAIN.findall(view.short())) if v is not None)
    return allowed


def offending_claims(text: str, views: Iterable[RunwayView]) -> list[float]:
    """Runway claims in `text` that are not the measured figure of any of `views` (none carried: every claim)."""
    allowed = _allowed_numbers(list(views))
    return [c for c in runway_claims(text) if not any(abs(c - a) <= _TOLERANCE for a in allowed)]


def enforce(text: str, views: Iterable[RunwayView], *, measured: RunwayView | None = None) -> str:
    """`text` with every sentence that states a different runway removed; the measured sentence stands in when given."""
    views = list(views)
    if not text or not offending_claims(text, views):
        return text
    out: list[str] = []
    replaced = False
    for sentence in _SENTENCES.split(text):
        if sentence in runway_sentences(sentence) and offending_claims(sentence, views):
            if measured is not None and not replaced:
                out.append(f"Nakit ömrü: {measured.text()}.")
                replaced = True
            continue
        out.append(sentence)
    return " ".join(s for s in out if s).strip()


def _walk(value: Any, views: list[RunwayView], measured: RunwayView | None) -> Any:
    if isinstance(value, str):
        return enforce(value, views, measured=measured)
    if isinstance(value, list):
        return [_walk(v, views, measured) for v in value]
    if isinstance(value, dict):
        return {k: _walk(v, views, measured) for k, v in value.items()}
    return value


def enforce_model(model: M, views: Iterable[RunwayView], *, measured: RunwayView | None = None) -> M:
    """The same check over every string field of a structured narrative (the shape is kept)."""
    data = _walk(model.model_dump(), list(views), measured)
    return type(model).model_validate(data)


__all__ = ["enforce", "enforce_model", "extract_numeric_claims", "offending_claims", "runway_claims"]
