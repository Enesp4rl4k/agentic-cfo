"""Run one process type of the product up to the point where it fails on purpose, with invented customer data in the
message. `python -m tests.support.log_entrypoints_driver <mode>`; started by tests/test_log_privacy_entrypoints.py, which
searches what the process printed. Never imported by the application.

  worker, worker-maintenance   `arq app.worker.<Settings>`: the module is imported as arq's CLI imports it (its own
                               telemetry and logging setup), arq's log config is applied the way `arq` does, and the
                               failures arq itself and our worker code log are produced; the process then dies on an
                               uncaught exception.
  scheduler                    the real APScheduler (as `app.scheduler` uses it) running a job that fails.
  script                       an operator script (`scripts/*.py` import `app`): an uncaught exception.
  thread                       an uncaught exception in a thread.
"""
from __future__ import annotations

import asyncio
import json
import logging
import logging.config
import os
import sys
import threading

CANARIES = json.loads(os.environ["PROBE_CANARIES"])
ROW = f"{CANARIES['name']} | {CANARIES['iban']} | {CANARIES['amount']} | {CANARIES['description']}"


def fail() -> None:
    raise ValueError(f"cannot read {ROW!r}")


def worker(settings: str) -> None:
    sys.argv = ["arq", f"app.worker.{settings}"]
    from arq.logs import default_log_config

    import app.worker as worker_module  # noqa: F401  (the import is the process start: telemetry, preflight, guard)

    logging.config.dictConfig(default_log_config(False))  # what the `arq` CLI does after importing the settings
    try:
        fail()
    except ValueError as exc:
        # arq/worker.py: logger.exception('%6.2fs ! %s failed, %s: %s', t, ref, e.__class__.__name__, e)
        logging.getLogger("arq.worker").exception("%6.2fs ! %s failed, %s: %s", 0.1, "job:abc", type(exc).__name__, exc)
        logging.getLogger("app.worker").exception("job failed")
        logging.getLogger("app.worker").warning("job failed: %s", exc)
    fail()


def scheduler() -> None:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    import app.scheduler  # noqa: F401  (import: telemetry/guard as in the API and worker processes)

    async def main() -> None:
        sched = AsyncIOScheduler()
        sched.add_job(fail, "date", id="statement_sync")
        sched.start()
        await asyncio.sleep(1.0)
        sched.shutdown(wait=False)

    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())


def script() -> None:
    import app  # noqa: F401  (every operator script imports app.*)

    fail()


def thread() -> None:
    import app  # noqa: F401

    t = threading.Thread(target=fail, name="import-worker")
    t.start()
    t.join()


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "worker":
        worker("WorkerSettings")
    elif mode == "worker-maintenance":
        worker("MaintenanceWorkerSettings")
    else:
        {"scheduler": scheduler, "script": script, "thread": thread}[mode]()
