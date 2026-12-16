"""Token counting that never reaches for the network.

`tiktoken` downloads its vocabulary (one file from a public blob store) the first time an encoding is built.
A production container with restricted egress must not wait on that, and a deployment with the AI off must not make
the call at all. So:

* AI off (`LLM_DATA_MODE=off`, or no real API key): nothing here touches tiktoken. The count is the deterministic
  estimate, 1 token ~ 4 characters. Token counts feed only the prompt-budget metadata of the narrative agents.
* AI on: the vocabulary is read from a file baked into the image (`backend/Dockerfile` fetches it at build time into
  `TIKTOKEN_CACHE_DIR`; the encoding name is pinned below). If that file is not there, or anything else in loading
  fails, the estimate is used and ONE warning is logged. tiktoken is not even asked when the file is missing, so a
  missing cache can never turn into a download.
"""
from __future__ import annotations

import logging
import os
import tempfile
from typing import Any

from app.config import get_settings
from app.core.llm_key import is_placeholder_key

logger = logging.getLogger(__name__)

# Pinned: the Dockerfile fetches exactly this encoding, and a different name would be a different (absent) file.
ENCODING_NAME = "cl100k_base"
VOCAB_URL = "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
# The file name tiktoken gives that URL in its cache (a digest of the URL); a test proves it is the one tiktoken writes.
VOCAB_CACHE_NAME = "9b5ad71b2ce5302211f9c61530b329a4922fc6a4"

# One slot, filled by the first AI-on call: {"tried": bool, "encoder": object | None}.
_state: dict[str, Any] = {"tried": False, "encoder": None}


def estimate_tokens(text: str) -> int:
    """The deterministic estimate: 1 token ~ 4 characters (never 0)."""
    return max(1, len(text) // 4)


def ai_may_run() -> bool:
    """Whether any model call could happen: a real key AND a data mode that is not off (or one an owner may relax)."""
    settings = get_settings()
    if is_placeholder_key(getattr(settings, "openai_api_key", "")):
        return False
    mode = str(getattr(settings, "llm_data_mode", "off")).strip().lower()
    return mode != "off" or bool(getattr(settings, "llm_org_may_relax", False))


def vocab_cache_file() -> str | None:
    """Where tiktoken keeps the vocabulary (its own rule: TIKTOKEN_CACHE_DIR, DATA_GYM_CACHE_DIR, a temp dir)."""
    cache_dir = os.environ.get("TIKTOKEN_CACHE_DIR", os.environ.get("DATA_GYM_CACHE_DIR"))
    if cache_dir is None:
        cache_dir = os.path.join(tempfile.gettempdir(), "data-gym-cache")
    if cache_dir == "":  # caching switched off: tiktoken would download on every build
        return None
    return os.path.join(cache_dir, VOCAB_CACHE_NAME)


def _encoder() -> Any | None:
    if _state["tried"]:
        return _state["encoder"]
    _state["tried"] = True
    try:
        cached = vocab_cache_file()
        if cached is None or not os.path.isfile(cached):
            raise FileNotFoundError("vocabulary file is not in the cache directory")
        import tiktoken

        _state["encoder"] = tiktoken.get_encoding(ENCODING_NAME)
    except Exception as exc:
        # Any failure (missing file, corrupt file, a download attempted anyway, a missing package) reads as "no exact
        # count": the estimate is used, once logged, and the user sees nothing.
        logger.warning(
            "token counting: exact tokenizer (%s) unavailable (%s); using the 4-characters-per-token estimate",
            ENCODING_NAME, type(exc).__name__,
        )
    return _state["encoder"]


def count_tokens(text: str) -> int:
    if not ai_may_run():
        return estimate_tokens(text)
    encoder = _encoder()
    if encoder is None:
        return estimate_tokens(text)
    return len(encoder.encode(text, disallowed_special=()))
