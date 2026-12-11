"""Preflight finding for the Host allow-list (split out of `preflight.py`, which is at the module-length ceiling)."""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.config import Settings
    from app.core.preflight import Finding


def host_findings(settings: Settings, env: Mapping[str, str]) -> list[Finding]:
    from app.core.preflight import _PRODUCTION_ENVS, _fatal, _warn, app_env

    if settings.allowed_host_list:
        return []
    explicit = _fatal if app_env(env) in _PRODUCTION_ENVS else _warn
    return [
        explicit(
            "allowed_hosts_missing",
            "ALLOWED_HOSTS is empty: the API would answer to any Host header. Set the public API host plus "
            "the hosts health checks use (e.g. api.example.com,localhost,127.0.0.1).",
        )
    ]
