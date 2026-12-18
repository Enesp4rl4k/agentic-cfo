"""What a log line may say about a failure while a statement is being read.

Policy (docs: PR "dış çağrı ve log maskesi"): logs carry ids, counts, column names, the error CLASS and where it
happened, and a file's extension plus a hash of its name. They never carry a row value, a counterparty name, an IBAN,
an amount, file contents, or the MESSAGE of an exception: parsers and the database build those messages out of the
very row that failed (`ValueError(f"cannot read {cell!r}")`, SQLAlchemy's `[parameters: (...)]`, pydantic's `input`).
`logger.exception` prints that message and so does `%s` of the exception; both are replaced by these helpers.

Since the central guard (app/core/log_guard.py, installed by `import app`) removes exception messages from EVERY log
record whatever a call site does, `logger.exception(...)`, `exc_info=True` and an exception passed as a `%s` argument are
safe. What the guard cannot reach is a string built from the message before logging sees it (`f"{exc}"`, `str(exc)`,
`exc.args`): use `exc_summary` there; tests/test_log_privacy_guard.py fails on those patterns.
"""
from __future__ import annotations

import hashlib
import logging
import os
import traceback
from collections.abc import Iterable, Mapping
from typing import Any

_FRAMES = 3


def exc_summary(exc: BaseException) -> str:
    """`ValueError at upload.py:read:41 < rows.py:emit:210`: class and innermost frames, never the message."""
    frames = traceback.extract_tb(exc.__traceback__)[-_FRAMES:]
    where = " < ".join(f"{os.path.basename(f.filename)}:{f.name}:{f.lineno}" for f in reversed(frames))
    return f"{type(exc).__name__} at {where}" if where else type(exc).__name__


def log_value(value: object) -> str:
    """A caller-supplied value (a path parameter, an id) made safe for one log line: no line breaks, bounded length."""
    return str(value).replace("\r", " ").replace("\n", " ")[:120]


def file_tag(name: str | os.PathLike[str] | None) -> str:
    """A file named in a log as `<10 hex of the name's hash>.<ext>`: the name itself can hold a company or person."""
    text = os.fspath(name) if name is not None else ""
    base = os.path.basename(text)
    ext = os.path.splitext(base)[1].lower()[:8]
    return f"{hashlib.sha256(base.encode('utf-8', 'replace')).hexdigest()[:10]}{ext}"


def validation_summary(errors: Iterable[Mapping[str, Any]]) -> str:
    """Pydantic's `errors()` without its `input` and `msg`: where (`body.rows.3.amount`) and which rule (`type`)."""
    parts = []
    for err in errors:
        loc = ".".join(str(p) for p in err.get("loc", ()))
        parts.append(f"{loc}:{err.get('type', '?')}")
    return f"{len(parts)} error(s): " + ", ".join(parts[:10])


# Libraries that log a statement WITH its bound parameters (every inserted row's values) when the level allows it:
# LOG_LEVEL=DEBUG on the root would otherwise print the rows of an upload. Their own level is pinned, whatever the root says.
PARAMETER_LOGGERS = ("aiosqlite", "sqlalchemy.engine", "sqlalchemy.pool", "asyncpg", "psycopg", "psycopg2")
# httpx logs `HTTP Request: GET https://host/path?query` at INFO for every outbound call, and so does every SDK built on it.
URL_LOGGERS = ("httpx", "httpcore")


def clamp_parameter_loggers() -> None:
    for name in (*PARAMETER_LOGGERS, *URL_LOGGERS):
        logging.getLogger(name).setLevel(logging.WARNING)
