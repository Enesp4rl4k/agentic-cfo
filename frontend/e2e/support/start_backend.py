"""Start the real API for the browser test on a fresh SQLite database.

No Docker, no Redis, no LLM key: SQLite builds its tables on startup, and an upload's
analysis runs inline when no broker answers (the product's own fallback for SQLite).
The database lives in `frontend/e2e/.run/` and is deleted first, so every run starts
from an empty company list.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN = HERE.parent / ".run"
BACKEND = HERE.parents[2] / "backend"
# The journey's simulated instant (playwright.config.ts sets E2E_CLOCK_INSTANT; this default is the same).
E2E_INSTANT = os.environ.get("E2E_CLOCK_INSTANT", "2026-11-25T10:00:00Z")


def wait_for_first_api() -> None:
    import time
    import urllib.request

    deadline = time.time() + 240
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{os.environ.get('E2E_API_BASE_PORT', '8000')}/api/v1/system/health", timeout=5)
            return
        except Exception:
            time.sleep(2)
    raise SystemExit("the first API never came up")


def main() -> None:
    port = os.environ.get("E2E_API_PORT") or os.environ.get("E2E_API_BASE_PORT", "8000")
    env = os.environ
    # The second API (E2E_WITH_MODEL=1) shares the first one's database and folder: it is the same
    # product with a model behind it (the stub), used only by the step that needs one. It waits
    # for the first to have built its database, and never deletes anything.
    with_model = env.get("E2E_WITH_MODEL") == "1"
    if with_model:
        wait_for_first_api()
    else:
        if RUN.exists():
            shutil.rmtree(RUN)  # only this folder, created by this script
        RUN.mkdir(parents=True)
    os.chdir(RUN)
    env.update(
        {
            "USE_SQLITE": "true",
            # An uploaded PDF is read by a child process that starts in backend/ (`pdf_isolation`), not in this folder: a relative
            # storage path would not be found there and every PDF would read as damaged. Absolute, in the run folder.
            "STORAGE_LOCAL_PATH": str(RUN / "uploads"),
            # The journey registers and signs in at once; verification has its own tests.
            "EMAIL_VERIFICATION_REQUIRED": "false",
            # The journey signs up six people through the open door (the screen and the API). The product's
            # default is `invite_only`; the invite-only refusal is proved by the second API (below) and the
            # invite flow end to end by the backend tests (tests/test_pilot_onboarding.py).
            "REGISTRATION_MODE": "open",
            "LANGGRAPH_CHECKPOINT": "memory",
            "LOG_FORMAT": "plain",
            # The journey owns the clock: the API's own scheduler (catch-up every 10 minutes) would run the Monday
            # briefing by itself on any Monday after 07:00 UTC, before the accountant has joined, and mail the owner
            # a briefing that the test means to be held. `support/probe.py monday-tick` runs the same job, once, at
            # the step that wants it (the held-or-sent rule itself: tests/test_monday_hold_clock.py).
            "SCHEDULER_ENABLED": "false",
            # ... and the journey's date: the API runs on the simulated instant the fixtures and the browser use
            # (fixtures.ts E2E_NOW), so "two days ago" is the same date on every run. Honoured only because
            # APP_ENV is `test`; preflight refuses APP_CLOCK_START in production (backend/app/core/clock.py).
            "APP_ENV": "test",
            "APP_CLOCK_START": E2E_INSTANT,
            # No model: the product answers from its templates, as it does without a key.
            "OPENAI_API_KEY": "llm-placeholder-e2e",
            "BACKEND_SECRET_KEY": env.get("BACKEND_SECRET_KEY", "e2e-throwaway-signing-key-0123456789abcdef"),
            "BACKEND_CORS_ORIGINS": "http://localhost:{0},http://127.0.0.1:{0}".format(env.get("E2E_WEB_PORT", "3000")),
            # Nothing is sent anywhere: no SMTP, so the outbox keeps what would have gone out.
            "SMTP_HOST": "",
            "SMTP_USER": "",
            # The journey accepts a PUBLISHED notice (the prompt links the text and asks once). Without these two links the
            # app asks nobody to confirm a text that does not exist (`NoticeGate`: tests/notice-gate.test.tsx).
            "PRIVACY_NOTICE_URL": "https://example.test/aydinlatma",
            "TERMS_URL": "https://example.test/kosullar",
            "PYTHONPATH": str(BACKEND) + os.pathsep + env.get("PYTHONPATH", ""),
        }
    )
    if with_model:
        # The same product with registration closed to strangers: one journey step proves the refusal.
        env["REGISTRATION_MODE"] = "invite_only"
        # A key that is not a placeholder, aimed at the stub (support/llm_stub.py): the stub answers
        # the boardroom's structured calls and refuses every other call with a 503.
        env["OPENAI_API_KEY"] = "e2e-stub-key-not-a-secret"
        env["LLM_BASE_URL"] = f"http://127.0.0.1:{env.get('E2E_LLM_PORT', '8099')}"
        # The product ships with the model off (LLM_DATA_MODE default off); this one API switches it on, on purpose.
        env["LLM_DATA_MODE"] = "masked"
    # The API's log goes to a file CI uploads when the run fails.
    with open(RUN / ("api-model.log" if with_model else "api.log"), "w", encoding="utf-8") as log:
        sys.exit(
            subprocess.call(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", port],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        )


if __name__ == "__main__":
    main()
