"""Whether the interactive API documentation (/docs, /redoc, /openapi.json) is served.

The route list is not data, but it is a map for anyone probing a pilot's public host. It stays in development and test
(SQLite) and is not served in production (USE_SQLITE=false) or in a demo stack (DEMO_MODE). `app.openapi()` still works
in-process, so `scripts/api_contract.py` and the contract test are unaffected.
"""

from __future__ import annotations

from typing import Any


def docs_urls(settings: Any) -> dict[str, str | None]:
    """The `docs_url`, `redoc_url` and `openapi_url` keyword arguments for FastAPI()."""
    if not settings.use_sqlite or settings.demo_mode:
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}
