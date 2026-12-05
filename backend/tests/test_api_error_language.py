"""
Guard: an API error a user can read must be Turkish.

The product is for small Turkish companies and the frontend shows `detail` as it comes, so an English
`detail=` reaches a person who did not ask for English. This scans `app/api/*.py` with the AST (not a
regex over the file) for the text of every `HTTPException` detail and fails on a string that looks English:

- `detail="..."` or `detail=f"..."` (and the second positional argument of `HTTPException(status, "...")`),
- a module-level constant either of those names (`detail=NOT_FOUND`),
- the `message` / `detail` strings of a dict given as `detail={...}`.

Two more rules sit beside the language check:

- Exception text never reaches a person. Inside an `except Exception` block, a `detail` that carries the
  exception (`str(exc)`, `f"...{exc}"`) is refused: the cause goes to the log (`logger.exception`) and the
  person reads one fixed Turkish sentence. A narrow, expected domain exception (`except PeriodError as exc`) may
  still pass its own message on, because its text is written for the person.
- A 404/403 raised inside a `try` is not a failure. When the `try` body raises an `HTTPException` (directly, or
  through a helper that does: `_HTTP_RAISERS`), an `except Exception` after it must be preceded by
  `except HTTPException: raise`, or the refusal turns into a 500 "try again".
- The product's words: a company is a "şirket" and a run is an "analiz", never "organizasyon" or "Job" (an
  English word and an internal term). `_FORBIDDEN_WORDS` is matched case-insensitively at the start of a word,
  so Turkish suffixes ("organizasyona", "Job'lar") are caught too.

A string looks English when it has no Turkish-specific letter and at least one word that is English and
not Turkish (see `_ENGLISH_WORDS`), or when it has several of those words even next to a Turkish letter.
Machine-readable keys, codes and the dynamic parts of an f-string are not text and are not looked at.

A value that is meant to stay English (a 404 that must look like FastAPI's own for a hidden route, a
reply only a mail provider reads) goes into `_TECHNICAL` with the reason. `_PENDING_OTHER_PRS` is the
temporary list of English strings in files another change owns; delete a line when that file is fixed
(the test fails on a line that is no longer English, so the change that fixes the file must delete it).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

_API = Path(__file__).resolve().parent.parent / "app" / "api"

_TURKISH_LETTERS = frozenset("çğıöşüÇĞİÖŞÜ")

# Words that are English and not Turkish. Words that are also Turkish (no, on, at, ok, is, an, or ...)
# are left out on purpose, so an ASCII-only Turkish sentence is not flagged.
_ENGLISH_WORDS = frozenset(
    [
        "the",
        "not",
        "found",
        "invalid",
        "must",
        "be",
        "been",
        "required",
        "failed",
        "failure",
        "fail",
        "unknown",
        "unsupported",
        "allowed",
        "valid",
        "access",
        "denied",
        "provide",
        "please",
        "first",
        "run",
        "retry",
        "shortly",
        "too",
        "many",
        "cannot",
        "only",
        "completed",
        "this",
        "that",
        "with",
        "from",
        "missing",
        "error",
        "unauthorized",
        "verification",
        "signature",
        "your",
        "are",
        "was",
        "were",
        "has",
        "have",
        "does",
        "exist",
        "exists",
        "enabled",
        "available",
        "expired",
        "schedule",
        "source",
        "sources",
        "least",
        "least",
        "within",
        "before",
        "after",
        "again",
        "try",
        "greater",
        "than",
        "should",
        "would",
        "could",
        "will",
        "cannot",
        "unable",
        "wrong",
    ]
)

# (file, normalized text) -> why it stays English. `{}` stands for the dynamic part of an f-string.
_TECHNICAL: dict[tuple[str, str], str] = {
    (
        "ops.py",
        "Not Found",
    ): "answers like FastAPI's own 404 so a hidden operations route looks absent",
    (
        "bot_webhooks.py",
        "Not found",
    ): "answers like FastAPI's own 404 so a disabled webhook looks absent",
    (
        "email_ingest.py",
        "unauthorized",
    ): "read by the mail provider's webhook, never rendered to a person",
}

# English strings in files that another open change owns. Delete a line when its file is translated.
_PENDING_OTHER_PRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("ws_alerts.py", "Rule '{}' not found."),
    }
)


# Words a user-facing detail never uses (see the module docstring). Matched at a word start, case-insensitively.
_FORBIDDEN_WORDS = re.compile(r"\b(job|organizasyon)", re.IGNORECASE)

# (file, normalized text) -> why the wording stays. Files another open change owns; delete the line when fixed.
_PENDING_WORDING: frozenset[tuple[str, str]] = frozenset(
    {("ws_alerts.py", "Organizasyona üye değilsiniz.")}
)

# (file, `detail` source) of an `except Exception` block that still passes the exception on, with the reason.
# Stale entries fail the test, so the change that fixes the site must delete its line.
_PENDING_PASSTHROUGH: dict[tuple[str, str], str] = {
    ("ws_alerts.py", "str(exc)"): "ws_alerts.py belongs to another open change",
}


def looks_english(text: str) -> bool:
    words = re.findall(r"[a-z]+", text.lower())
    hits = {w for w in words if w in _ENGLISH_WORDS}
    if not hits:
        return False
    if any(ch in _TURKISH_LETTERS for ch in text):
        return len(hits) >= 3
    return True


def _text(node: ast.AST | None, constants: dict[str, ast.AST]) -> str | None:
    if isinstance(node, ast.Name):
        return _text(constants.get(node.id), constants)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(p.value if isinstance(p, ast.Constant) else "{}" for p in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _text(node.left, constants), _text(node.right, constants)
        return None if left is None and right is None else (left or "") + (right or "")
    return None


def _detail_nodes(tree: ast.Module) -> list[ast.AST]:
    found: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "detail":
            found.append(node.value)
        elif (
            isinstance(node, ast.Call)
            and getattr(node.func, "id", None) == "HTTPException"
            and len(node.args) > 1
        ):
            found.append(node.args[1])
    return found


def detail_texts(api_dir: Path = _API) -> list[tuple[str, int, str]]:
    """(file, line, text) for every detail string under `api_dir`."""
    out: list[tuple[str, int, str]] = []
    for path in sorted(api_dir.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        constants: dict[str, ast.AST] = {}
        for stmt in tree.body:
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
            ):
                constants[stmt.targets[0].id] = stmt.value
            elif (
                isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.target, ast.Name)
                and stmt.value is not None
            ):
                constants[stmt.target.id] = stmt.value
        for node in _detail_nodes(tree):
            texts: list[str | None] = []
            if isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values, strict=True):
                    if isinstance(key, ast.Constant) and key.value in ("message", "detail"):
                        texts.append(_text(value, constants))
            else:
                texts.append(_text(node, constants))
            for text in texts:
                if text is not None:
                    out.append((path.name, getattr(node, "lineno", 0), text))
    return out


def english_details(api_dir: Path = _API) -> list[tuple[str, int, str]]:
    """(file, line, text) for every detail string under `api_dir` that looks English."""
    return [(f, line, t) for f, line, t in detail_texts(api_dir) if looks_english(t)]


def forbidden_wording(api_dir: Path = _API) -> list[tuple[str, int, str]]:
    """(file, line, text) for every detail string that says "organizasyon" or "Job"."""
    return [(f, line, t) for f, line, t in detail_texts(api_dir) if _FORBIDDEN_WORDS.search(t)]


def _is_broad(handler: ast.ExceptHandler) -> bool:
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(k, ast.Name) and k.id in ("Exception", "BaseException") for k in kinds)


def passthrough_in_source(source: str) -> list[tuple[int, str]]:
    """(line, `detail` source) of every `detail` inside an `except Exception as x` that uses `x`."""
    out: list[tuple[int, str]] = []
    for handler in ast.walk(ast.parse(source)):
        if not isinstance(handler, ast.ExceptHandler) or not handler.name or not _is_broad(handler):
            continue
        for node in ast.walk(handler):
            value = None
            if isinstance(node, ast.keyword) and node.arg == "detail":
                value = node.value
            elif (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", None) == "HTTPException"
                and len(node.args) > 1
            ):
                value = node.args[1]
            if value is not None and any(
                isinstance(n, ast.Name) and n.id == handler.name for n in ast.walk(value)
            ):
                out.append((value.lineno, ast.unparse(value)))
    return out


# Helpers whose job is to raise an HTTPException (a 404 for something that is not the caller's).
_HTTP_RAISERS = frozenset({"load_owned_job", "_load_dashboard_for_job", "_get_pnl"})

# (file, line of the `except Exception`) that may swallow an HTTPException, with the reason. Stale entries fail.
_ALLOWED_SWALLOW: dict[tuple[str, int], str] = {}


def swallowed_http_in_source(source: str) -> list[int]:
    """Lines of `except Exception` clauses whose `try` body raises an HTTPException that no earlier clause lets through."""
    out: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Try):
            continue
        raises = False
        for stmt in node.body:
            for n in ast.walk(stmt):
                if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
                    raises = raises or getattr(n.exc.func, "id", None) == "HTTPException"
                elif isinstance(n, ast.Call):
                    raises = raises or ast.unparse(n.func).split(".")[-1] in _HTTP_RAISERS
        if not raises:
            continue
        for i, handler in enumerate(node.handlers):
            if not _is_broad(handler):
                continue
            earlier = [ast.unparse(h.type) if h.type else "" for h in node.handlers[:i]]
            if not any("HTTPException" in e for e in earlier):
                out.append(handler.lineno)
    return out


def swallowed_http(api_dir: Path = _API) -> list[tuple[str, int]]:
    return [
        (path.name, line)
        for path in sorted(api_dir.glob("*.py"))
        for line in swallowed_http_in_source(path.read_text(encoding="utf-8"))
    ]


def exception_passthroughs(api_dir: Path = _API) -> list[tuple[str, int, str]]:
    out: list[tuple[str, int, str]] = []
    for path in sorted(api_dir.glob("*.py")):
        out += [(path.name, line, src) for line, src in passthrough_in_source(path.read_text(encoding="utf-8"))]
    return out


def test_no_english_error_text_in_api() -> None:
    allowed = set(_TECHNICAL) | _PENDING_OTHER_PRS
    bad = [(f, line, t) for f, line, t in english_details() if (f, t) not in allowed]
    assert not bad, (
        "English text in an API error a user can read; write it in Turkish "
        "(or, for a value that must stay English, list it in _TECHNICAL with the reason):\n  "
        + "\n  ".join(f"app/api/{f}:{line}: {t!r}" for f, line, t in bad)
    )


def test_no_exception_text_in_api_errors() -> None:
    bad = [(f, line, s) for f, line, s in exception_passthroughs() if (f, s) not in _PENDING_PASSTHROUGH]
    assert not bad, (
        "An `except Exception` block puts the exception into the error a user reads. Log it with "
        "`logger.exception(...)` and answer with a fixed Turkish sentence:\n  "
        + "\n  ".join(f"app/api/{f}:{line}: detail={s}" for f, line, s in bad)
    )


def test_a_refusal_inside_try_is_not_swallowed_by_except_exception() -> None:
    bad = [(f, line) for f, line in swallowed_http() if (f, line) not in _ALLOWED_SWALLOW]
    assert not bad, (
        "A `try` raises an HTTPException (404/403) and its `except Exception` would answer 500 instead; "
        "put `except HTTPException: raise` before it:\n  "
        + "\n  ".join(f"app/api/{f}:{line}" for f, line in bad)
    )
    assert not sorted(set(_ALLOWED_SWALLOW) - set(swallowed_http())), "stale _ALLOWED_SWALLOW entry"


def test_swallow_detector_goes_red_on_the_unguarded_shape() -> None:
    unguarded = (
        "try:\n    await load_owned_job(db, i, u)\nexcept Exception:\n    raise HTTPException(500, 'x')\n"
        "try:\n    raise HTTPException(404, 'y')\nexcept Exception:\n    pass\n"
    )
    assert swallowed_http_in_source(unguarded) == [3, 7]
    guarded = (
        "try:\n    await load_owned_job(db, i, u)\nexcept HTTPException:\n    raise\n"
        "except Exception:\n    raise HTTPException(500, 'x')\n"
    )
    assert swallowed_http_in_source(guarded) == []


def test_no_organizasyon_or_job_in_api_errors() -> None:
    bad = [(f, line, t) for f, line, t in forbidden_wording() if (f, t) not in _PENDING_WORDING]
    assert not bad, (
        'Say "şirket" for the company and "analiz" for a run, not "organizasyon" / "Job":\n  '
        + "\n  ".join(f"app/api/{f}:{line}: {t!r}" for f, line, t in bad)
    )


def test_passthrough_detector_sees_the_leaks_and_spares_the_fixed_text() -> None:
    leaky = (
        "try:\n    pass\nexcept Exception as exc:\n"
        "    raise HTTPException(status_code=500, detail=str(exc))\n"
        "try:\n    pass\nexcept (ValueError, Exception) as e:\n"
        '    raise HTTPException(500, f"Hata: {e}")\n'
    )
    assert [s for _l, s in passthrough_in_source(leaky)] == ["str(exc)", "f'Hata: {e}'"]
    fixed = (
        "try:\n    pass\nexcept Exception:\n    logger.exception('x')\n"
        "    raise HTTPException(status_code=500, detail='Olmadı.')\n"
        "try:\n    pass\nexcept PeriodError as exc:\n"
        "    raise HTTPException(status_code=409, detail=str(exc))\n"
    )
    assert passthrough_in_source(fixed) == []
    assert _FORBIDDEN_WORDS.search("Job bulunamadı.") and _FORBIDDEN_WORDS.search("Organizasyona üye değilsiniz.")
    assert _FORBIDDEN_WORDS.search("Bu job'a ait") and not _FORBIDDEN_WORDS.search("Bu analiz bulunamadı.")


def test_allowlists_have_no_stale_entries() -> None:
    present = {(f, t) for f, _line, t in english_details()}
    stale = sorted((set(_TECHNICAL) | _PENDING_OTHER_PRS) - present)
    assert not stale, (
        "An allowlist entry is no longer an English detail; delete it from _TECHNICAL / "
        f"_PENDING_OTHER_PRS: {stale}"
    )
    wording = {(f, t) for f, _line, t in forbidden_wording()}
    assert not sorted(_PENDING_WORDING - wording), f"stale _PENDING_WORDING: {sorted(_PENDING_WORDING - wording)}"
    leaks = {(f, s) for f, _line, s in exception_passthroughs()}
    assert not sorted(set(_PENDING_PASSTHROUGH) - leaks), (
        f"stale _PENDING_PASSTHROUGH: {sorted(set(_PENDING_PASSTHROUGH) - leaks)}"
    )


def test_detector_tells_english_from_turkish() -> None:
    for english in (
        "Job not found.",
        "Invalid category 'x'. Valid: {}",
        "Access denied.",
        "CEO analysis failed: {}",
        "min_severity must be info | warning | critical",
        "Schedule not found",
    ):
        assert looks_english(english), english
    for turkish in (
        "Analiz bulunamadı.",
        "Hesabınız bir şirkete bağlı değil.",
        "Entegrasyon bulunamadı.",
        "Organizasyona üye değilsiniz.",
        "cash_crisis parametreleri gerekli",
        "Bu işlem için owner rolü gerekli.",
        "Demo modu kapalı.",
    ):
        assert not looks_english(turkish), turkish
