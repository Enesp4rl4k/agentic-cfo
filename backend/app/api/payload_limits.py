"""Robustness bounds for the free-form JSON a caller may attach to an analysis request.

`POST /analyze/{job_id}` takes a `budget_input` and `POST /ceo/analyze` (and `-async`) take a `budget` and `transactions`, each with
no shape at all: a deeply nested or enormous value was accepted and handed on to the pipeline. These are limits on SHAPE only
(depth, number of values, number of characters), chosen far above what any caller sends (the screens send none of them; a budget
is a handful of lines per category; a statement is some thousands of rows). They are not business thresholds and decide nothing
about the figures: a value over a bound is refused with a plain 422 and nothing is run.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, model_validator

MAX_DEPTH = 8                  # {"items": [{"category": "x", "months": [{"v": 1}]}]} is 5 levels deep
BUDGET_MAX_VALUES = 20_000     # keys, items and scalars together
BUDGET_MAX_CHARS = 500_000     # characters of all text values and keys together
ROWS_MAX_VALUES = 400_000      # 20 000 rows of 20 fields
ROWS_MAX_CHARS = 10_000_000


def _refuse(what: str, why: str) -> HTTPException:
    return HTTPException(status_code=422, detail=f"{what} çok büyük ya da çok iç içe: {why}. Hiçbir şey çalıştırılmadı; veriyi küçültüp yeniden gönderin.")


def check_shape(value: Any, what: str, *, max_values: int, max_chars: int) -> None:
    """Raise a plain 422 when `value` is nested deeper than `MAX_DEPTH`, or holds more than `max_values` values or `max_chars` characters.

    Iterative: a hostile depth is refused at the first level over the bound, never walked."""
    values = chars = 0
    stack: list[tuple[Any, int]] = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        values += 1
        if values > max_values:
            raise _refuse(what, f"en fazla {max_values:,} değer olabilir".replace(",", "."))
        if isinstance(item, dict | list):
            if depth > MAX_DEPTH:
                raise _refuse(what, f"en fazla {MAX_DEPTH} iç içe düzey olabilir")
            if isinstance(item, dict):
                for key, child in item.items():
                    chars += len(str(key))
                    stack.append((child, depth + 1))
            else:
                stack.extend((child, depth + 1) for child in item)
        elif isinstance(item, str):
            chars += len(item)
        if chars > max_chars:
            raise _refuse(what, f"en fazla {max_chars:,} karakter olabilir".replace(",", "."))


def check_budget(value: Any, what: str = "Bütçe verisi") -> None:
    if value is not None:
        check_shape(value, what, max_values=BUDGET_MAX_VALUES, max_chars=BUDGET_MAX_CHARS)


def check_rows(value: Any, what: str = "İşlem listesi") -> None:
    if value is not None:
        check_shape(value, what, max_values=ROWS_MAX_VALUES, max_chars=ROWS_MAX_CHARS)


class AnalyzeRequest(BaseModel):
    """Optional request body for POST /analyze/{job_id}."""
    budget_input: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _bounded(self) -> AnalyzeRequest:
        check_budget(self.budget_input)
        return self
