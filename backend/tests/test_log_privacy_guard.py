"""The static half of the log-privacy guarantee: app code may not build a string out of an exception's message and log it.

The runtime half is `app/core/log_guard.py`: whatever a call site does with `logger.exception(...)`, `exc_info=True` or an
exception passed as a `%s` argument, the message never reaches a handler. What it cannot see is a string that already
holds the message when logging gets it (`f"... {exc}"`, `str(exc)`, `repr(exc)`, `exc.args`, `extra={"x": str(exc)}`),
and tracebacks printed outside logging (`traceback.print_exc()`). This file fails on those patterns in `app/`.

A site that deliberately logs a message that is authored by us and holds no customer data (a configuration error raised
by our own validation) says so on the line: `# log-guard: ok <why>`. Nothing else is exempt.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log", "fatal"}
# Wrapping the exception in one of these yields a class name, a location or a number: never the message.
SAFE_CALLS = {"type", "exc_summary", "validation_summary", "extract_tb", "isinstance", "issubclass", "http_status", "is_provider_rejection", "_error_code", "id"}
SAFE_ATTRS = {"__class__", "__name__", "__qualname__", "__traceback__", "status_code", "errno", "returncode", "code"}
TRACEBACK_TEXT = {"print_exc", "print_exception", "format_exc", "format_exception", "format_exception_only", "TracebackException"}
MARK = "# log-guard: ok"
# `log_guard.py` is the guard itself (it formats exceptions on purpose, after removing the messages).
EXEMPT_FILES = {"core/log_guard.py"}


def _py_files() -> list[Path]:
    return sorted(p for p in APP.rglob("*.py") if p.relative_to(APP).as_posix() not in EXEMPT_FILES)


def _parents(tree: ast.AST) -> None:
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            child._parent = node  # type: ignore[attr-defined]


def _is_log_call(node: ast.Call) -> bool:
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr in LOG_METHODS):
        return False
    base = ast.unparse(func.value).lower()
    return "log" in base or base in {"root", "_log", "warnings"}


def _scopes(tree: ast.AST) -> list[tuple[ast.AST, set[str]]]:
    """(body to inspect, names that hold an exception there): each `except X as name` handler, and each function with a
    parameter named or annotated like an exception."""
    scopes: list[tuple[ast.AST, set[str]]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.name:
            scopes.append((node, {node.name}))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = set()
            for arg in [*node.args.args, *node.args.kwonlyargs, *node.args.posonlyargs]:
                ann = ast.unparse(arg.annotation) if arg.annotation else ""
                if arg.arg in {"exc", "exception"} or ann.endswith(("Exception", "Error", "BaseException")):
                    names.add(arg.arg)
            if names:
                scopes.append((node, names))
    return scopes


def _unsafe_use(name_node: ast.Name) -> str | None:
    """Why this use of an exception variable renders its message into a string, or None when it cannot."""
    node: ast.AST = name_node
    parent = getattr(node, "_parent", None)
    # `exc.response.status_code`, `exc.errors()`: judge the whole chain by its last attribute
    chain = []
    while isinstance(parent, ast.Attribute) and parent.value is node:
        chain.append(parent.attr)
        node, parent = parent, getattr(parent, "_parent", None)
    if chain and chain[-1] in SAFE_ATTRS:
        return None
    if isinstance(parent, ast.Call) and parent.func is node:  # exc.errors(), exc.json()
        node, parent = parent, getattr(parent, "_parent", None)
    # wrapped, at any depth below the log call, in a helper that returns a class, a place or a number
    up = parent
    while up is not None and not (isinstance(up, ast.Call) and _is_log_call(up)):
        if isinstance(up, ast.Call):
            fn = up.func
            called = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if called in SAFE_CALLS and node in up.args:
                return None
        node, up = up, getattr(up, "_parent", None)
    node = name_node
    for _attr in chain:
        node = node._parent  # type: ignore[attr-defined]
    parent = getattr(node, "_parent", None)
    if chain:
        return "exc." + ".".join(chain)
    if isinstance(parent, ast.keyword) and parent.arg == "exc_info":
        return None
    if isinstance(parent, ast.Call) and node in parent.args:
        fn = parent.func
        called = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
        if called in {"str", "repr", "format", "ascii", "print"}:
            return f"{called}(exc)"
        return None if isinstance(fn, ast.Attribute) and fn.attr in LOG_METHODS else f"passed to {called or '?'}()"
    if isinstance(parent, ast.FormattedValue):
        return "f-string"
    if isinstance(parent, ast.BinOp):
        return "% / + formatting"
    return None


def _scan_log_calls(path: Path) -> list[str]:
    return _scan_log_source(path.read_text(encoding="utf-8"), path.relative_to(APP.parent).as_posix())


def _scan_log_source(source: str, rel: str) -> list[str]:
    lines = source.splitlines()
    tree = ast.parse(source)
    _parents(tree)
    found: list[str] = []
    for scope, names in _scopes(tree):
        # variables built from an exception in this scope: `msg = str(exc)` then `logger.warning(msg)`
        tainted: set[str] = set()
        for node in ast.walk(scope):
            if isinstance(node, ast.Assign) and any(
                isinstance(n, ast.Name) and n.id in names and _unsafe_use(n) for n in ast.walk(node.value)
            ):
                tainted |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        for call in [n for n in ast.walk(scope) if isinstance(n, ast.Call) and _is_log_call(n)]:
            span = "\n".join(lines[call.lineno - 1 : (call.end_lineno or call.lineno)])
            if MARK in span:
                continue
            for name in [n for n in ast.walk(call) if isinstance(n, ast.Name)]:
                why = _unsafe_use(name) if name.id in names else (f"variable built from an exception ({name.id})" if name.id in tainted else None)
                if why:
                    found.append(f"{rel}:{call.lineno}: {why}")
                    break
    return sorted(set(found))


def _scan_traceback_and_print(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source)
    _parents(tree)
    found: list[str] = []
    rel = path.relative_to(APP.parent).as_posix()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr in TRACEBACK_TEXT and isinstance(func.value, ast.Name) and func.value.id == "traceback":
                if MARK not in lines[node.lineno - 1]:
                    found.append(f"{rel}:{node.lineno}: traceback.{func.attr}() renders the message outside logging")
            elif isinstance(func, ast.Name) and func.id == "print":
                names = {h.name for h in ast.walk(tree) if isinstance(h, ast.ExceptHandler) and h.name}
                if any(isinstance(n, ast.Name) and n.id in names for a in node.args for n in ast.walk(a)) and MARK not in lines[node.lineno - 1]:
                    found.append(f"{rel}:{node.lineno}: print() of an exception")
    return found


def test_no_app_code_logs_a_string_built_from_an_exception_message():
    found = [item for path in _py_files() for item in _scan_log_calls(path)]
    assert not found, (
        "A log call renders an exception's message into a string before logging sees it, so the central guard "
        "(app/core/log_guard.py) cannot remove it. Log `exc_summary(exc)` (app/core/log_safe.py), pass the exception "
        "itself as a %s argument, or use `exc_info=True`:\n  " + "\n  ".join(found)
    )


def test_no_app_code_renders_a_traceback_or_prints_an_exception_outside_logging():
    found = [item for path in _py_files() for item in _scan_traceback_and_print(path)]
    assert not found, "\n  ".join(found)


def test_the_scanner_sees_each_unsafe_form():
    """The guard above is only worth something if it fires: one case per pattern it exists to catch."""
    cases = {
        "f-string": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning(f"x {e}")\n',
        "str()": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", str(e))\n',
        "repr()": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", repr(e))\n',
        "args": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", e.args)\n',
        "extra": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x", extra={"error": str(e)})\n',
        "tainted": 'def f():\n    try:\n        pass\n    except Exception as e:\n        text = str(e)\n        logger.warning(text)\n',
        "param": 'def f(exc: Exception):\n    logger.error(f"x {exc}")\n',
        "concat": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x " + e)\n',
        "attribute of the exception": 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", e.response.text)\n',
    }
    for label, code in cases.items():
        assert _scan_log_source(code, "probe.py"), f"the scanner missed the `{label}` form"
    marked = 'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning(f"x {e}")  # log-guard: ok authored text\n'
    assert _scan_log_source(marked, "probe.py") == []
    tb = ast.parse("import traceback\ntraceback.print_exc()\n")
    assert any(isinstance(n, ast.Call) for n in ast.walk(tb))


@pytest.mark.parametrize(
    "code",
    [
        'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.exception("x")\n',
        'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", e)\n',
        'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", exc_summary(e))\n',
        'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x %s", type(e).__name__)\n',
        'def f():\n    try:\n        pass\n    except Exception as e:\n        logger.warning("x", exc_info=e)\n',
    ],
)
def test_the_scanner_leaves_the_safe_forms_alone(code):
    assert _scan_log_source(code, "probe.py") == []


def test_the_guard_is_installed_by_importing_the_app():
    import app  # noqa: F401
    from app.core import log_guard

    assert log_guard.is_installed()
