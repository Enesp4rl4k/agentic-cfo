"""A soft failure is visible, counted and never a programming error in disguise.

Three features in a row turned out to have NEVER worked because a broad `except Exception` read a bug (a wrong
keyword argument, a type mismatch against PostgreSQL, a misspelt name) as the normal condition it was written
for ("model unavailable", "table missing", "no data"). The caller then showed a template, an empty list or a
zero that looked like a real result.

The rule this module carries:

* a handler may turn an EXPECTED failure (a network or database outage, a provider error, a malformed file) into
  an explicit degraded state that says so;
* a PROGRAMMING error (`PROGRAMMING_ERRORS`) is never that state: it propagates, or, where the user-facing flow
  must not crash, it is counted and logged at ERROR and the flow shows its degraded state anyway;
* the log line carries the site and the exception TYPE only, never the message (which may hold a figure, a
  name or part of a prompt);
* the count is in process (like `platform/llm_egress/refusals.py`) and `/ready` shows it to a platform operator
  as `degraded_since_start`.

Usage, inside a handler that used to swallow everything:

    except Exception as exc:
        degraded.soft_fail("alerts.history", exc)      # re-raises a programming error, else counts + logs
        raise HTTPException(503, "Uyarı geçmişi okunamadı.") from exc

`tests/test_silent_failure_guard.py` fails when a new broad handler appears that neither narrows nor calls
`soft_fail` / `report`.
"""
from __future__ import annotations

import logging
from collections import Counter

logger = logging.getLogger(__name__)

_COUNTS: Counter[str] = Counter()

# What a bug looks like. KeyError/IndexError are lookups that the code expected to succeed; a handler that
# expects a missing key says `except KeyError` itself, it does not need the broad form.
_BUILTIN_PROGRAMMING = (
    TypeError, AttributeError, NameError, KeyError, IndexError, ImportError, AssertionError, NotImplementedError,
)


def _sqlalchemy_programming() -> tuple[type[BaseException], ...]:
    try:
        from sqlalchemy import exc as sa
    except ImportError:  # pragma: no cover - sqlalchemy is a hard dependency
        return ()
    # ProgrammingError: bad SQL / a type or column the database rejects (the `record_analysis` bug on PostgreSQL).
    # DataError: a value the column cannot hold. InterfaceError: the driver was used wrongly. ArgumentError and
    # InvalidRequestError: the ORM / session API was misused. A DOWN database is OperationalError: expected.
    return (sa.ProgrammingError, sa.DataError, sa.InterfaceError, sa.ArgumentError, sa.InvalidRequestError)


def is_programming_error(exc: BaseException) -> bool:
    """True for the exceptions that mean "this code is wrong", not "the world is unavailable"."""
    return isinstance(exc, _BUILTIN_PROGRAMMING + _sqlalchemy_programming())


def report(site: str, exc: BaseException) -> None:
    """Count one swallowed failure and log it at ERROR: the site and the exception type, nothing else."""
    _COUNTS[site] += 1
    logger.error("degraded: site=%s exception=%s", site, type(exc).__name__)


def soft_fail(site: str, exc: BaseException, *, propagate_programming: bool = True) -> None:
    """Call first in a broad handler. A programming error is re-raised (`propagate_programming`, the default)
    or, for a flow that must not crash, counted and logged like any other failure; every other failure is
    counted and logged. Returns only when the caller may show its explicit degraded state."""
    if propagate_programming and is_programming_error(exc):
        report(site, exc)
        raise exc
    report(site, exc)


def counts() -> dict[str, int]:
    return dict(_COUNTS)


def reset() -> None:
    _COUNTS.clear()
