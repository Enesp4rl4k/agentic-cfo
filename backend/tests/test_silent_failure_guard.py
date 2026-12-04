"""Regression guard: no NEW broad exception handler without a decision.

A broad handler (`except Exception`, bare `except`, `except BaseException`, `contextlib.suppress(Exception)`) that
does not re-raise or call `degraded.soft_fail` / `degraded.report` reads a programming error (TypeError,
AttributeError, NameError, KeyError, ImportError, a PostgreSQL type mismatch) as the normal condition it was
written for. Three features in a row never worked for that reason (ReasoningLoop, record_analysis, the usage
meter). This test makes the next one a red build instead of a month of silence:

* a new broad handler fails here until it is narrowed to the exceptions it really expects, re-raises programming
  errors (`app/core/degraded.py`), or gets a justified entry in `tests/silent_failure_allowlist.py` (class B: the
  soft-fail of an external dependency that is logged; class C: cleanup / best effort);
* the allow-list may not keep entries for handlers that no longer exist, and the deferred class-A debt may only
  shrink.

See docs/engineering/sessiz-hatalar-2026-12.md. Scan it yourself: `python scripts/broad_handlers.py`.
"""
from __future__ import annotations

from scripts import broad_handlers as bh
from tests.silent_failure_allowlist import ALLOWED, DEFERRED_A, OFF_LIMITS

# The class-A debt (handlers known to mask a programming error, not yet fixed). Lower it when you fix some;
# the test fails if the table grows. Never add a handler to DEFERRED_A: fix it.
DEFERRED_A_CEILING = 219

_TRACKED = set(ALLOWED) | set(DEFERRED_A) | set(OFF_LIMITS)


def _fmt(keys):
    return "\n  ".join(sorted(keys))


def test_a_new_broad_handler_needs_a_decision():
    new = {s.key for s in bh.scan()} - _TRACKED
    assert not new, (
        "New broad exception handler(s). Narrow them to the exceptions they expect, re-raise programming errors "
        "(app/core/degraded.py: degraded.soft_fail(site, exc)), or - only for an external-dependency soft-fail that "
        "is logged (B) or harmless cleanup (C) - add a justified entry to tests/silent_failure_allowlist.py:\n  "
        + _fmt(new)
    )


def test_the_allow_list_has_no_stale_entries():
    stale = _TRACKED - {s.key for s in bh.scan()}
    assert not stale, "Handler fixed or removed: delete its entry from tests/silent_failure_allowlist.py:\n  " + _fmt(stale)


def test_allow_list_entries_are_justified_and_class_a_is_not_allowed():
    for key, (cls, reason) in ALLOWED.items():
        assert cls in {"B", "C"}, f"{key}: class {cls!r}; a class A handler is fixed, not allow-listed"
        assert len(reason.strip()) >= 15, f"{key}: a one-line reason is required"
    assert not (set(ALLOWED) & set(DEFERRED_A)), "a site is either allowed or deferred, not both"


def test_the_deferred_class_a_debt_only_shrinks():
    assert len(DEFERRED_A) <= DEFERRED_A_CEILING, (
        f"{len(DEFERRED_A)} deferred class-A handlers, the ceiling is {DEFERRED_A_CEILING}: a new handler that "
        "masks programming errors must be fixed, not deferred"
    )


# ── the scanner itself ────────────────────────────────────────────────────────

_SAMPLE = '''
import contextlib

def swallow():
    try:
        pass
    except Exception:
        return 0

def bare():
    try:
        pass
    except:
        pass

def base():
    try:
        pass
    except BaseException:
        pass

def in_tuple():
    try:
        pass
    except (ValueError, Exception):
        return None

def suppressed():
    with contextlib.suppress(Exception):
        pass

def narrow():
    try:
        pass
    except (OSError, ValueError):
        return 0

def reraises():
    try:
        pass
    except Exception as exc:
        log(exc)
        raise

def translates():
    try:
        pass
    except Exception as exc:
        raise RuntimeError("x") from exc

def counted():
    try:
        pass
    except Exception as exc:
        degraded.soft_fail("site", exc)
        return []

def twice():
    try:
        pass
    except Exception:
        raise
    try:
        pass
    except Exception:
        return 1
'''


def test_the_scanner_finds_exactly_the_swallowing_handlers():
    sites = bh.scan_source(_SAMPLE)
    assert sorted(s.func for s in sites) == ["bare", "base", "in_tuple", "suppressed", "swallow", "twice"]
    by_func = {s.func: s for s in sites}
    assert by_func["swallow"].shape == "return-const" and by_func["swallow"].returns == "0"
    assert by_func["twice"].ordinal == 2  # a fixed neighbour does not renumber the others
    assert by_func["bare"].caught == "bare" and by_func["suppressed"].kind == "suppress"
