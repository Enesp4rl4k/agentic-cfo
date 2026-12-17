"""The one place that keeps an exception's MESSAGE out of every log record the process emits.

Why: `log_safe.py` gives call sites the right helpers, but 100+ sites (`logger.exception`, `%s` of an exception,
`exc_info=True`) print `str(exc)`, and parsers, SQLAlchemy and pydantic build that text out of the very row that
failed (`ValueError(f"cannot read {cell!r}")`, `[parameters: (...)]`, `input_value=...`). Fixing each call site leaves the
next one open, so the guarantee lives here and holds whatever a call site does.

How: every record on its way to ANY handler passes `logging.Handler.handle`, the single door of every handler class
(console, file, JSON, uvicorn's and arq's own, pytest's, Sentry's `EventHandler` and `BreadcrumbHandler`, the
`lastResort` stderr handler), whichever logger made the record and whenever the handler was added. That door is wrapped
once, here, and `sanitize_record` runs before the first handler sees the record:

  * `exc_info` is replaced by a copy of the exception chain (`__cause__`, `__context__`, exception groups) in which
    every exception keeps its class, module and traceback and loses its message, args and notes. Stack frames stay,
    so the class and the file:function:line of the failure remain; local variables are not part of a traceback's text
    and no formatter here prints them. `exc_text` (the formatter's cache) is dropped so a message cached earlier cannot
    be reused.
  * an exception passed as a `%s`/`%r` argument or as the message itself becomes `Class at file:function:line`.
  * `Formatter.formatException` is wrapped too, for a formatter that is handed an exception directly.

`install()` also routes what bypasses logging: `sys.excepthook`, `threading.excepthook`, `sys.unraisablehook` (log the
failure through the guarded logger instead of letting the interpreter print the message) and `warnings.showwarning`
(category and place, never the text: pandas and openpyxl warn with cell values).

Not caught here, by construction: a string that already holds the message before logging sees it (`f"... {exc}"`,
`str(exc)`, `repr(exc)`, `extra={"x": str(exc)}`). `tests/test_log_privacy_guard.py` fails on those patterns in app code.

`app/__init__.py` calls `install()`, so every process that imports any app module (API, arq workers, scheduler, MCP
server, alembic, the operator scripts, the parser children) is covered without each one remembering to.
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
import traceback
import warnings
import weakref
from collections.abc import Mapping
from types import TracebackType
from typing import Any

_MARK = "_log_guard_done"
_MAX_CHAIN = 25
_MAX_ALLOWED_MESSAGE = 300

# ── What an exception message may still say ───────────────────────────────────────────────────────────────────────
# Narrow and explicit. An entry names the exception class EXACTLY (`module.QualName`), a pattern that must match the
# WHOLE message, and why that message cannot hold a customer's data. Anything not listed is withheld. Add an entry
# only for a third-party message that is a fixed phrase about the infrastructure, never one that echoes a parameter.
_ALLOWED: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "builtins.ConnectionRefusedError",
        re.compile(r"\[Errno (?:111|61|10061)\] (?:Connect call failed \('[0-9a-fA-F.:]+', \d{1,5}(?:, \d+, \d+)?\)|Connection refused)"),
        "errno text plus the address of OUR database/cache: infrastructure, no request data",
    ),
    (
        "socket.gaierror",
        re.compile(r"\[Errno -?\d+\] (?:Name or service not known|Temporary failure in name resolution|getaddrinfo failed)"),
        "fixed resolver phrase; the host name is not part of it",
    ),
    (
        "redis.exceptions.ConnectionError",
        re.compile(r"Error (?:\d+|-?\d+) connecting to [\w.-]+:\d{1,5}\. [A-Za-z0-9 ]{1,60}\."),
        "redis host:port of our own cache and the OS error phrase",
    ),
    (
        "redis.exceptions.TimeoutError",
        re.compile(r"Timeout (?:reading from|connecting to) [\w.-]+:\d{1,5}"),
        "redis host:port of our own cache",
    ),
    (
        "asyncpg.exceptions.InvalidPasswordError",
        re.compile(r'password authentication failed for user "[\w.-]{1,63}"'),
        "the database role of the deployment; tells an operator the credentials are wrong",
    ),
    (
        "asyncpg.exceptions.CannotConnectNowError",
        re.compile(r"the database system is (?:starting up|shutting down)"),
        "fixed server phrase",
    ),
    (
        "httpx.ConnectError",
        re.compile(r"All connection attempts failed|\[Errno -?\d+\] [A-Za-z ]{3,60}"),
        "httpx connect failures carry no URL; only the OS error phrase",
    ),
    (
        "httpx.HTTPStatusError",
        re.compile(
            r"(?:Client|Server) error '\d{3} [A-Za-z ]{2,40}' for url '[^'?#\s]{1,200}'"
            r"(?:\nFor more information check: https://developer\.mozilla\.org/[A-Za-z0-9/._-]+)?"
        ),
        "status line and the URL WITHOUT query or fragment: the path names a route, not a row",
    ),
)

# A connect-phase SQLAlchemy error has no `[SQL: ...]` / `[parameters: ...]` block; one with a statement always has both,
# and the parameters are the row. The allowance is the absence of that block, and the dialect's wording of a refused or
# failed connect.
_SQLA_CONNECT = re.compile(
    r"\((?:sqlalchemy\.[\w.]+|asyncpg\.[\w.]+|psycopg2?\.[\w.]+|sqlite3\.[\w.]+)\)[^\[\]]{0,300}?"
    r"(?:\(Background on this error at: https://sqlalche\.me/e/[\w./]+\))?"
)
_SQLA_NAMES = {
    "sqlalchemy.exc.OperationalError",
    "sqlalchemy.exc.InterfaceError",
    "sqlalchemy.exc.TimeoutError",
}


def allowed_message(type_name: str, message: str) -> str:
    """`message` when this exact class has a matching allowlist entry, else the empty string."""
    if not message or len(message) > _MAX_ALLOWED_MESSAGE:
        return ""
    for name, pattern, _reason in _ALLOWED:
        if type_name == name and pattern.fullmatch(message):
            return message
    if type_name in _SQLA_NAMES and "[SQL:" not in message and "[parameters:" not in message and _SQLA_CONNECT.fullmatch(message):
        return message
    return ""


def _qualified(tp: type) -> str:
    return f"{tp.__module__}.{tp.__qualname__}"


# ── A copy of an exception chain without messages ─────────────────────────────────────────────────────────────────
_classes: weakref.WeakKeyDictionary[type, type] = weakref.WeakKeyDictionary()  # a class made at run time can go away


def _scrubbed_class(original: type) -> type:
    """A class that prints exactly like `original` (same module and qualified name) and is not it: no constructor
    arguments, no custom `__str__`, so nothing can rebuild a message."""
    cached = _classes.get(original)
    if cached is not None:
        return cached
    if issubclass(original, BaseExceptionGroup):
        base: type = ExceptionGroup if issubclass(original, Exception) else BaseExceptionGroup
    elif issubclass(original, Exception):
        base = Exception
    else:
        base = BaseException
    made = type(original.__name__, (base,), {"__module__": original.__module__, "__qualname__": original.__qualname__})
    _classes[original] = made
    return made


def scrub_exception(exc: BaseException | None, _memo: dict[int, BaseException] | None = None, _depth: int = 0) -> BaseException | None:
    """The same chain (class, traceback, cause, context, group members), every message removed."""
    if exc is None:
        return None
    memo = _memo if _memo is not None else {}
    if id(exc) in memo:
        return memo[id(exc)]
    cls = _scrubbed_class(type(exc))
    try:
        text = str(exc)
    except Exception:
        text = ""
    kept = allowed_message(_qualified(type(exc)), text)
    if isinstance(exc, BaseExceptionGroup):
        members = [m for m in (scrub_exception(x, memo, _depth + 1) for x in exc.exceptions) if m is not None] if _depth < _MAX_CHAIN else []
        new = cls(kept, members or [Exception()])
    else:
        new = cls(kept) if kept else cls()
    memo[id(exc)] = new
    new.__traceback__ = exc.__traceback__
    if _depth < _MAX_CHAIN:
        cause = scrub_exception(exc.__cause__, memo, _depth + 1)
        if isinstance(cause, BaseException):
            new.__cause__ = cause  # NOSONAR S5707: narrowed by isinstance to an exception
        context = scrub_exception(exc.__context__, memo, _depth + 1)
        if isinstance(context, BaseException):
            new.__context__ = context  # NOSONAR S5707: narrowed by isinstance to an exception
    new.__suppress_context__ = exc.__suppress_context__  # last: assigning `__cause__` sets it
    return new


def scrub_exc_info(exc_info: Any) -> Any:
    """A `(type, value, tb)` triple (or `True`-style resolved tuple) with the message removed; anything else unchanged."""
    if isinstance(exc_info, BaseException):
        exc_info = (type(exc_info), exc_info, exc_info.__traceback__)
    if not (isinstance(exc_info, tuple) and len(exc_info) == 3 and isinstance(exc_info[1], BaseException)):
        return exc_info
    value = scrub_exception(exc_info[1])
    assert value is not None
    return (type(value), value, exc_info[2])


def describe(exc: BaseException) -> str:
    """`ValueError at upload.py:read:41 < rows.py:emit:210` for an exception that ended up as a log argument."""
    frames = traceback.extract_tb(exc.__traceback__)[-3:]
    where = " < ".join(f"{os.path.basename(f.filename)}:{f.name}:{f.lineno}" for f in reversed(frames))
    name = type(exc).__name__
    return f"{name} at {where}" if where else name


_TB_HEADER = "Traceback (most recent call last):"
_CHAIN_LINES = (
    "The above exception was the direct cause of the following exception:",
    "During handling of the above exception, another exception occurred:",
)
_EXC_NAME = re.compile(r"^([A-Za-z_][\w.]*)(?::|$)")


def scrub_traceback_text(text: str) -> str:
    """A traceback ALREADY rendered into a string (Starlette hands uvicorn `traceback.format_exc()` as the lifespan
    failure message): frames and source lines stay, the exception line keeps its class and loses its message, and so do
    the continuation lines of a multi-line message. Text that is not a traceback is returned unchanged; a rendered
    exception GROUP (prefixed `| `) is cut off rather than guessed at."""
    if _TB_HEADER not in text:
        return text
    out: list[str] = []
    in_message = False
    for line in text.split("\n"):
        stripped = line.lstrip(" |+-")
        if stripped.startswith(("Exception Group Traceback", "ExceptionGroup", "BaseExceptionGroup")) or (
            line.startswith(("  |", "  +")) and stripped
        ):
            out.append("[exception group text withheld]")
            break
        if line.startswith(_TB_HEADER):
            in_message = False
            out.append(line)
        elif in_message:
            if line.strip() in _CHAIN_LINES or line.startswith(_TB_HEADER) or not line.strip():
                in_message = False
                out.append(line)
            # else: a continuation line of the message: dropped
        elif line.startswith(("  File ", "    ", "  ")) or not line.strip() or line.strip() in _CHAIN_LINES:
            out.append(line)
        else:
            match = _EXC_NAME.match(line)
            out.append(f"{match.group(1)}: [message withheld]" if match else "[message withheld]")
            in_message = True
    return "\n".join(out)


def _scrub_arg(arg: Any) -> Any:
    return describe(arg) if isinstance(arg, BaseException) else arg


_URL_QUERY = re.compile(r"(https?://[^\s?#'\"<>]+)\?[^\s'\"<>]*")


def strip_url_queries(text: str) -> str:
    """`https://host/path?iban=...&amount=...` becomes `https://host/path?[query removed]`: the query string of an
    outbound call (httpx logs every request line at INFO) is where an ERP lookup puts a counterparty or an amount."""
    return _URL_QUERY.sub(r"\1?[query removed]", text)


def _scrub_urls(record: logging.LogRecord) -> None:
    if record.name == "uvicorn.access" and isinstance(record.args, tuple) and len(record.args) >= 3 and isinstance(record.args[2], str):
        # uvicorn's access line: (client, method, full_path, http_version, status): the full path carries our own query
        # strings (a search for a counterparty, an amount filter)
        path = record.args[2]
        if "?" in path:
            record.args = (*record.args[:2], path.split("?", 1)[0] + "?[query removed]", *record.args[3:])
        return
    if not isinstance(record.msg, str):
        return
    try:
        text = record.getMessage()  # args may be objects (httpx.URL) whose text is the URL
    except Exception:
        return  # a malformed format string is logging's own error to report
    if "://" in text and "?" in text:
        record.msg = strip_url_queries(text)
        record.args = ()


def _values(args: Any) -> list[Any]:
    return list(args.values()) if isinstance(args, Mapping) else list(args) if isinstance(args, tuple) else []


def _tb_in_args(args: Any) -> bool:
    values = args.values() if isinstance(args, Mapping) else args if isinstance(args, tuple) else ()
    return any(isinstance(a, str) and _TB_HEADER in a for a in values)


def sanitize_record(record: logging.LogRecord) -> None:
    """Idempotent, in place, never raises: on any failure the exception and the arguments are dropped, not kept."""
    if record.__dict__.get(_MARK):
        return
    try:
        if record.exc_info:
            record.exc_info = scrub_exc_info(record.exc_info)
            record.exc_text = None  # a message cached by a formatter that ran before this guard
        if isinstance(record.msg, BaseException):
            record.msg = describe(record.msg)
        args = record.args
        if isinstance(args, tuple):
            if any(isinstance(a, BaseException) for a in args):
                record.args = tuple(_scrub_arg(a) for a in args)
        elif isinstance(args, Mapping):
            if any(isinstance(a, BaseException) for a in args.values()):
                record.args = {k: _scrub_arg(v) for k, v in args.items()}
        if isinstance(record.msg, str) and (_TB_HEADER in record.msg or _tb_in_args(record.args)):
            record.msg = scrub_traceback_text(record.getMessage())
            record.args = ()
        for key, value in list(record.__dict__.items()):
            if isinstance(value, BaseException):  # `extra={"error": exc}`: the JSON formatter would `str()` it
                record.__dict__[key] = describe(value)
        _scrub_urls(record)
    except Exception:  # fail closed
        record.exc_info = None
        record.exc_text = None
        record.args = ()
        record.msg = "log record dropped by log_guard: it could not be made safe"
    record.__dict__[_MARK] = True


# ── Installation ──────────────────────────────────────────────────────────────────────────────────────────────────
_installed = False
_ORIGINAL_HANDLE = logging.Handler.handle
_ORIGINAL_FORMAT_EXCEPTION = logging.Formatter.formatException


def _guarded_handle(self: logging.Handler, record: logging.LogRecord) -> Any:
    sanitize_record(record)
    return _ORIGINAL_HANDLE(self, record)


def _guarded_format_exception(self: logging.Formatter, ei: Any) -> str:
    return _ORIGINAL_FORMAT_EXCEPTION(self, scrub_exc_info(ei))


def _log_uncaught(logger_name: str, text: str, exc_type: type[BaseException], exc: BaseException | None, tb: TracebackType | None) -> None:
    if exc is None:
        return
    if exc.__traceback__ is None and tb is not None:
        exc = exc.with_traceback(tb)
    logging.getLogger(logger_name).critical(text, exc_info=(exc_type, exc, tb))


def _excepthook(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, tb)
        return
    _log_uncaught("app.uncaught", "Unhandled exception, process is exiting", exc_type, exc, tb)


def _thread_excepthook(args: threading.ExceptHookArgs) -> None:
    if args.exc_type is SystemExit or args.exc_value is None:
        return
    name = args.thread.name if args.thread else "?"
    _log_uncaught("app.uncaught", f"Unhandled exception in thread {name}", args.exc_type, args.exc_value, args.exc_traceback)


def _unraisablehook(unraisable: Any) -> None:
    if unraisable.exc_value is None:
        return
    _log_uncaught("app.uncaught", "Unraisable exception", unraisable.exc_type, unraisable.exc_value, unraisable.exc_traceback)


_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _showwarning(message: Any, category: type[Warning], filename: str, lineno: int, file: Any = None, line: str | None = None) -> None:
    """Category and place. The text stays only for a warning raised from our own code (a startup warning we wrote:
    `warnings.warn("Registration warning: ...")`); pandas and openpyxl warn from their own files, with cell values."""
    where = f"{os.path.basename(str(filename))}:{lineno}"
    name = getattr(category, "__name__", "Warning")
    if os.path.abspath(str(filename)).startswith(_APP_DIR + os.sep):
        logging.getLogger("py.warnings").warning("%s at %s: %s", name, where, str(message)[:500])
    else:
        logging.getLogger("py.warnings").warning("%s at %s", name, where)


def install() -> None:
    """Idempotent. Safe to call from every entry point and from tests."""
    global _installed
    if _installed:
        return
    logging.Handler.handle = _guarded_handle  # type: ignore[method-assign]
    logging.Formatter.formatException = _guarded_format_exception  # type: ignore[method-assign]
    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    sys.unraisablehook = _unraisablehook
    warnings.showwarning = _showwarning  # type: ignore[assignment]
    _installed = True


def is_installed() -> bool:
    return _installed and logging.Handler.handle is _guarded_handle
