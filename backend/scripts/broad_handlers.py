"""Inventory of broad exception handlers in backend/app (AST based).

A "broad" handler is one that can swallow a programming error (TypeError, AttributeError, NameError,
KeyError, ImportError, sqlalchemy ProgrammingError ...) together with the failure it was written for:

- `except:` / `except Exception:` / `except BaseException:` (also inside a tuple),
- `with contextlib.suppress(Exception | BaseException):`.

A handler whose body re-raises (a bare `raise`, or `raise X from exc`) or calls `degraded.soft_fail(...)` /
`degraded.report(...)` (app/core/degraded.py: a programming error propagates, or is counted and logged at ERROR)
is not counted: the error is not swallowed silently, only observed or translated.

Used by `tests/test_silent_failure_guard.py` (the regression guard) and runnable by hand:

    python backend/scripts/broad_handlers.py            # one line per site
    python backend/scripts/broad_handlers.py --json     # machine readable
    python backend/scripts/broad_handlers.py --summary  # counts per body shape

Sites are keyed by (file, enclosing function qualname, ordinal inside that function), never by line number,
so an unrelated edit above a handler does not invalidate the allow-list.
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"

_BROAD = {"Exception", "BaseException"}
# Module-level helpers that wrap `degraded.soft_fail` (programming errors propagate): llm_structured.
_HANDLERS = {"_template_or_raise"}
_LOG_METHODS = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log"}


@dataclass(frozen=True)
class Site:
    file: str  # posix path relative to backend/
    line: int
    func: str  # enclosing qualname, "<module>" at module level
    ordinal: int  # n-th broad handler inside `func`
    kind: str  # "except" | "suppress"
    caught: str  # "Exception", "bare", "BaseException", "(A, Exception)"
    shape: str  # see _shape()
    log_level: str  # "", "debug", "info", "warning", "error", "exception"
    returns: str  # the literal that is returned/assigned instead, "" when none

    @property
    def key(self) -> str:
        return f"{self.file}::{self.func}#{self.ordinal}"


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _is_broad_type(node: ast.AST | None) -> str:
    if node is None:
        return "bare"
    if isinstance(node, ast.Tuple):
        names = [_name(e) for e in node.elts]
        if any(n in _BROAD for n in names):
            return "(" + ", ".join(names) + ")"
        return ""
    n = _name(node)
    return n if n in _BROAD else ""


def _reraises(body: list[ast.stmt]) -> bool:
    for stmt in body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Raise):
                return True
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"soft_fail", "report"}
                and _name(node.func.value) == "degraded"
            ) or (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _HANDLERS):
                return True
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                break
    return False


def _literal(node: ast.AST | None) -> str:
    if node is None:
        return "None"
    try:
        return ast.unparse(node)[:40]
    except Exception:  # noqa: BLE001  (script helper)
        return "?"


def _log_level(body: list[ast.stmt]) -> str:
    level = ""
    order = ["debug", "info", "warning", "warn", "error", "exception", "critical"]
    for stmt in body:
        for node in ast.walk(stmt):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _LOG_METHODS
                and _name(node.func.value).lower() in {"logger", "log", "logging", "_logger", "_log"}
            ):
                lvl = node.func.attr
                if not level or order.index(lvl if lvl in order else "info") > order.index(level):
                    level = lvl
    return level


def _shape(body: list[ast.stmt]) -> tuple[str, str]:
    """(shape, returned literal). Shapes: pass, continue, return-const, return-expr, assign-default,
    log-only, other."""
    stmts = [s for s in body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    non_log = [
        s
        for s in stmts
        if not (
            isinstance(s, ast.Expr)
            and isinstance(s.value, ast.Call)
            and isinstance(s.value.func, ast.Attribute)
            and s.value.func.attr in _LOG_METHODS
        )
    ]
    if not non_log:
        return ("log-only" if stmts else "pass"), ""
    last = non_log[-1]
    if isinstance(last, ast.Pass):
        return "pass", ""
    if isinstance(last, ast.Continue | ast.Break):
        return "continue", ""
    if isinstance(last, ast.Return):
        if last.value is None or isinstance(last.value, ast.Constant):
            return "return-const", _literal(last.value)
        if isinstance(last.value, ast.List | ast.Dict | ast.Tuple | ast.Set) and not any(
            isinstance(n, ast.Name) for n in ast.walk(last.value)
        ):
            return "return-const", _literal(last.value)
        return "return-expr", _literal(last.value)
    if isinstance(last, ast.Assign | ast.AnnAssign):
        return "assign-default", _literal(getattr(last, "value", None))
    return "other", ""


class _Visitor(ast.NodeVisitor):
    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.stack: list[str] = []
        self.counts: Counter[str] = Counter()
        self.sites: list[Site] = []

    def _scope(self) -> str:
        return ".".join(self.stack) or "<module>"

    def _add(self, node: ast.AST, kind: str, caught: str, body: list[ast.stmt], *, handled: bool) -> None:
        # The ordinal counts every broad handler, handled ones included, so that fixing one (re-raise, soft_fail)
        # does not renumber the keys of its neighbours in the same function.
        func = self._scope()
        self.counts[func] += 1
        if handled:
            return
        shape, ret = _shape(body)
        self.sites.append(
            Site(self.rel, node.lineno, func, self.counts[func], kind, caught, shape, _log_level(body), ret)
        )

    def _enter(self, node: ast.AST, name: str) -> None:
        self.stack.append(name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._enter(node, node.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._enter(node, node.name)

    visit_AsyncFunctionDef = visit_FunctionDef  # noqa: N815

    def visit_Try(self, node: ast.Try) -> None:
        for handler in node.handlers:
            caught = _is_broad_type(handler.type)
            if caught:
                self._add(handler, "except", caught, handler.body, handled=_reraises(handler.body))
        self.generic_visit(node)

    visit_TryStar = visit_Try  # noqa: N815

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and _name(call.func) == "suppress":
                if any(_name(a) in _BROAD for a in call.args):
                    self._add(node, "suppress", "Exception", [ast.Pass()], handled=False)
        self.generic_visit(node)

    visit_AsyncWith = visit_With  # noqa: N815


def scan_source(source: str, rel: str = "app/example.py") -> list[Site]:
    v = _Visitor(rel)
    v.visit(ast.parse(source, filename=rel))
    return v.sites


def scan(root: Path = APP, base: Path = BACKEND) -> list[Site]:
    sites: list[Site] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(base).as_posix()
        sites.extend(scan_source(path.read_text(encoding="utf-8"), rel))
    return sites


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args(argv)
    sites = scan()
    if args.json:
        json.dump([asdict(s) | {"key": s.key} for s in sites], sys.stdout, indent=1)
    elif args.summary:
        print(len(sites), "broad handlers")
        for shape, n in Counter(s.shape for s in sites).most_common():
            print(f"  {shape:15} {n}")
        for lvl, n in Counter(s.log_level or "(none)" for s in sites).most_common():
            print(f"  log {lvl:10} {n}")
    else:
        for s in sites:
            print(f"{s.file}:{s.line} {s.func} [{s.caught}] {s.shape} log={s.log_level or '-'} ret={s.returns}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
