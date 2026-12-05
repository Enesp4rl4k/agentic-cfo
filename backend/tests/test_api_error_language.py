"""
Guard: an API error a user can read must be Turkish.

The product is for small Turkish companies and the frontend shows `detail` as it comes, so an English
`detail=` reaches a person who did not ask for English. This scans `app/api/*.py` with the AST (not a
regex over the file) for the text of every `HTTPException` detail and fails on a string that looks English:

- `detail="..."` or `detail=f"..."` (and the second positional argument of `HTTPException(status, "...")`),
- a module-level constant either of those names (`detail=NOT_FOUND`),
- the `message` / `detail` strings of a dict given as `detail={...}`.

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
        ("chat.py", "Job not found."),
        ("chat.py", "Job must be completed to use chat. Status: {}"),
        ("chat.py", "Dashboard data not found. Ensure analysis is complete."),
        (
            "chat.py",
            "Provide at least one of: ceo_result, cto_result, or job_id. "
            "Run /ceo/analyze or /cto/analyze first, then pass the result here.",
        ),
        ("ws_alerts.py", "Rule '{}' not found."),
    }
)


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


def english_details(api_dir: Path = _API) -> list[tuple[str, int, str]]:
    """(file, line, text) for every detail string under `api_dir` that looks English."""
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
                if text is not None and looks_english(text):
                    out.append((path.name, getattr(node, "lineno", 0), text))
    return out


def test_no_english_error_text_in_api() -> None:
    allowed = set(_TECHNICAL) | _PENDING_OTHER_PRS
    bad = [(f, line, t) for f, line, t in english_details() if (f, t) not in allowed]
    assert not bad, (
        "English text in an API error a user can read; write it in Turkish "
        "(or, for a value that must stay English, list it in _TECHNICAL with the reason):\n  "
        + "\n  ".join(f"app/api/{f}:{line}: {t!r}" for f, line, t in bad)
    )


def test_allowlists_have_no_stale_entries() -> None:
    present = {(f, t) for f, _line, t in english_details()}
    stale = sorted((set(_TECHNICAL) | _PENDING_OTHER_PRS) - present)
    assert not stale, (
        "An allowlist entry is no longer an English detail; delete it from _TECHNICAL / "
        f"_PENDING_OTHER_PRS: {stale}"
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
