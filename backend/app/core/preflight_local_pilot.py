"""Preflight for the local pilot mode (split out of `preflight.py`, which is at the module-length ceiling).

`LOCAL_PILOT_MODE=true` opens sign-up without an invitation, skips e-mail verification and puts the new company on the
pilot plan. That is right for one laptop and wrong anywhere else, so every way it could be on where it must not be is
FATAL: `APP_ENV=production|prod|staging`, a database that is not SQLite, a bind address that is not loopback.
Unlike the other fatal findings these stop the process in EVERY environment (`refuse`): a laptop that is
"not production" is exactly where it could be left on by mistake.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.config import Settings
    from app.core.preflight import Finding

CODE_UNSAFE = "local_pilot_unsafe"


def is_active(settings: Settings, env: Mapping[str, str] | None = None) -> bool:
    from app.core import local_pilot

    return local_pilot.active(settings, os.environ if env is None else env)


def findings(settings: Settings, env: Mapping[str, str] | None = None) -> list[Finding]:
    from app.core import local_pilot
    from app.core.preflight import _fatal, _warn

    if not settings.local_pilot_mode:
        return []
    found = local_pilot.problems(settings, os.environ if env is None else env)
    if found:
        return [_fatal(CODE_UNSAFE, "LOCAL_PILOT_MODE=true is refused: " + "; ".join(found) + ". Unset LOCAL_PILOT_MODE.")]
    return [_warn("local_pilot_active", "LOCAL_PILOT_MODE: open sign-up, no verification e-mail, pilot plan, this computer only. Not for real deployments.")]


def refuse(findings: list[Finding]) -> None:
    """Raise `PreflightError` when the mode is on where it must not be, whatever the environment."""
    from app.core.preflight import PreflightError

    bad = [f for f in findings if f.code == CODE_UNSAFE]
    if bad:
        logging.getLogger(__name__).critical("preflight [%s]: %s", CODE_UNSAFE, bad[0].message)
        raise PreflightError("Preflight failed:\n" + "\n".join(f"  - [{f.code}] {f.message}" for f in bad))
