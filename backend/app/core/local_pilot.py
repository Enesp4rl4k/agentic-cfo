"""Local pilot mode: one guided pilot on one Windows laptop (`scripts/pilot/`, docs/ops/yerel-pilot.md).

What it changes, and only while it is active:

* anybody may open an account without an invitation (`services/registration.py`),
* no verification e-mail is needed (`services/email_verification.py`),
* the company created by that account starts on the existing "pilot" plan instead of "free"
  (`api/org.py`, `usage_meter.grant_pilot_plan`). No plan's limits, defaults or prices change.

It must be impossible to switch on where real companies are. `active()` is True only when ALL hold:
`LOCAL_PILOT_MODE=true`, SQLite, an `APP_ENV` that is not production/prod/staging, and `LOCAL_PILOT_BIND`
(the address the start script gave uvicorn) is a loopback address. If the setting is on but any of these
fails, `active()` is False (the mode fails closed) and preflight reports a FATAL finding that stops the
process (`core/preflight_local_pilot.py`). Requests from a non-loopback peer are refused while it is active
(`middleware/local_pilot_guard.py`), so a mis-bound socket still does not serve a stranger.
"""
from __future__ import annotations

import ipaddress
import os
from collections.abc import Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.config import Settings

_PRODUCTION_ENVS = frozenset({"production", "prod", "staging"})


def is_loopback(host: str | None) -> bool:
    """A loopback IP literal (127.0.0.0/8 or ::1). A name such as `localhost` is not accepted: it is not an address."""
    if not host:
        return False
    try:
        return ipaddress.ip_address(host.strip().strip("[]")).is_loopback
    except ValueError:
        return False


def problems(settings: Settings, environ: Mapping[str, str] | None = None) -> list[str]:
    """Why the mode may not run with these settings; empty when it is off or safe. Plain sentences (for preflight)."""
    if not settings.local_pilot_mode:
        return []
    env = os.environ if environ is None else environ
    found: list[str] = []
    declared = env.get("APP_ENV", "").strip().lower()
    if declared in _PRODUCTION_ENVS:
        found.append(f"APP_ENV={declared}: the local pilot mode (open sign-up, no verification, pilot plan) must never run where real companies sign in")
    if not settings.use_sqlite:
        found.append("USE_SQLITE=false: the local pilot mode is for one laptop with SQLite, never a shared database")
    if not is_loopback(settings.local_pilot_bind):
        found.append(
            f"LOCAL_PILOT_BIND={settings.local_pilot_bind!r} is not a loopback address (127.0.0.1 or ::1): "
            "the mode may only listen on this computer"
        )
    return found


def active(settings: Settings | None = None, environ: Mapping[str, str] | None = None) -> bool:
    """Whether the local pilot mode is on AND safe. Fails closed."""
    if settings is None:
        from app.config import get_settings

        settings = get_settings()
    return bool(settings.local_pilot_mode) and not problems(settings, environ)
