# Backend dependency pinning

Every backend environment (CI, `e2e.yml`, `backend/Dockerfile`) installs with

    pip install -r requirements.txt -c constraints.txt

- `backend/requirements.txt` is the human-edited list of **direct** dependencies. Every line is `name==version`.
- `backend/constraints.txt` pins **every** package pip installs, direct and transitive. It is generated, never edited by hand.
- `backend/tests/test_dependency_pins.py` fails when a direct dependency is not an exact pin, when the two files disagree, when an install line in the workflows or the Dockerfile omits `-c constraints.txt`, and (in the Backend CI job, `CHECK_INSTALLED_PINS=1`) when the installed environment differs from the lock in either direction.

Why: this product handles companies' financial data. A numerical library that changes between two runs changes forecasts; a crypto library that changes between two runs changes behaviour. A dependency changes when a person decides it does, in a reviewed diff.

The lock is a plain version list for Python 3.12 on Linux (it includes `uvloop`, for example). It carries no hashes. Hash-pinning (`pip-compile --generate-hashes`, `--require-hashes`) is the next step if the owner wants it.

## Bump one dependency deliberately

1. Read the changelog. Do not take a major version here without a migration plan (Sentry 3.x is such a case; the LangChain 0.2 to 1.x move was taken deliberately, see below; Pillow 13 and WeasyPrint 70 were taken deliberately in the PDF-parser security PR, see below).
2. Edit the one line in `backend/requirements.txt`.
3. Regenerate the lock on Linux with Python 3.12 (a throwaway `python:3.12-slim` container or a CI job; not a Windows or macOS environment, whose resolution differs). Install **without** `-c`, so pip resolves the new set, then freeze it:

       python -m venv /tmp/lock
       /tmp/lock/bin/pip install -r requirements.txt
       /tmp/lock/bin/pip freeze --all | grep -vi '^pip==' | tr 'A-Z_' 'a-z-' | sort

   (`tr` normalises names to lower case with hyphens; `pip freeze` writes `name==version` lines.) Replace the package lines of `constraints.txt`, keep its header, update the "Origin" line. Only the packages in your diff and their dependencies should change; if dozens of lines move, something floated and needs a look.
4. Run the suite: `pytest tests/`, `mypy --config-file mypy_strict.ini`, `ruff check app/`, and the pins test with `CHECK_INSTALLED_PINS=1`.
5. **Numerical libraries (`numpy`, `scipy`, `scikit-learn`, `statsmodels`, `pandas`, `patsy`, `joblib`):** also re-run the forecast and eval golden tests (`pytest -m eval` and the forecast/anomaly tests) and compare the outputs, not only pass or fail. A change in a forecast figure needs a human to say it is expected.
5b. **PDF libraries (`pdfminer.six`, `pdfplumber`, `pymupdf`, `pillow`):** the suite generates its PDFs and has no real bank-statement fixture, so it cannot see a change in extracted text. Run `backend/scripts/pdf_extraction_snapshot.py` (usage in its docstring) in the old and the new environment and diff the two JSON files; any difference in text, tables or word boxes is a finding to read, not to merge past. For the 0.11.3 -> 0.11.9 / 20231228 -> 20251230 bump the diff was empty on the seven-file synthetic corpus.
6. **Crypto and auth (`cryptography`, `bcrypt`, `passlib`, `PyJWT`):** confirm login, token issue and verify, and the connector-secret decrypt of an existing ciphertext still work.
7. Commit `requirements.txt` and `constraints.txt` together, one dependency (or one coherent group) per PR.

## Security scan is blocking

The `security` job in `.github/workflows/ci.yml` runs Trivy on `backend/` (direct pins) and on a copy of `constraints.txt` (the full set) with `exit-code: 1` and severity HIGH/CRITICAL: any finding not named in `.trivyignore.yaml` fails the pull request. Both scans reported 0 on 2026-11-26 after the langchain upgrade (job summary table). There is no blanket `ignore-unfixed`: three orjson advisories (CVE-2026-120506, CVE-2026-111182, CVE-2026-111186; no fixed release exists) are accepted by name until 2027-01-21, decided by the owner on 2026-12-22 with reachability through the Postgres checkpointer still unverified; nothing else is accepted, and an entry needs its reason and an expiry date at most 90 days out. A new unfixed advisory in any other package fails the job. Follow-ups left open: Sentry 3.x, base images, GitHub Actions pinning, and openai 2.x (which would also clear the LOW advisory GHSA-r7w7-9xr2-qq2r in langchain-openai).

## LangGraph checkpoints (agent state)

Production resolves `LANGGRAPH_CHECKPOINT` to `postgres` (explicit `memory` or `sqlite` wins). The saver is `langgraph-checkpoint-postgres` over a `psycopg` 3 connection pool (`psycopg[binary]`, `psycopg-pool`, pinned like everything else); the app's own drivers stay asyncpg and psycopg2. Before 2026-11-27 that package was not installed, the factory failed on import and the app silently ran on per-process memory ("DURABILITY LOST"): no resume after a restart, none across the API and worker processes.

- **Tables** `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` belong to the library, not to Alembic. `checkpointer._postgres_saver` creates and migrates them (`setup()`, idempotent) under a Postgres advisory lock, so processes starting together do not race. `scripts/schema_drift.py` ignores them (`checkpointer.LIBRARY_TABLES`).
- **What uses it**: only the CFO graph (`run_cfo_pipeline`). **Nothing reads a checkpoint back**: no production code resumes a run (an ARQ retry or `resume_run` recomputes from scratch) and no tool inspects the rows. They are written once per super-step and kept `RETENTION_CHECKPOINT_DAYS` (default 3), a short window in which an operator could look at a crashed run by hand.
- **Thread id** is `<org_id>:<job_id>:<run_id>`, built only by `checkpointer.checkpoint_config` (→ `checkpoint_data.thread_key`; `tests/test_checkpoint_thread_ids.py` fails on any other construction). The organisation prefix keeps one tenant from loading another's checkpoint and is what erasure selects on. The run id is new for every run, so a run never starts on top of an earlier run's channel values (`budget_input`, a skipped node's output) and two runs on one job (the worker's analysis and `/muhasebe/tr-vertical`, say) never write one thread.
- **No organisation, no checkpoint**: `checkpoint_config` refuses an organisation id that is not a UUID (`InvalidTargetError`); `run_cfo_pipeline` runs such a job (`org_id` NULL) on `cfo_graph_ephemeral`, compiled without a checkpointer, and logs it. Every caller passes the job's organisation, including the CEO pipeline (`run_ceo_pipeline(org_id=...)` from `/ceo/analyze-from-job`).
- **Strict deserialisation**: the savers use `JsonPlusSerializer(allowed_msgpack_modules=checkpointer.STATE_TYPES)`: a row rebuilds only the library's safe types and the app's state dataclasses; anything else comes back as plain data. `checkpoint_config` also sets an explicit `recursion_limit` (25; the graph is acyclic with 13 nodes).
- **No silent fallback in production** (`is_production`: not SQLite, or `APP_ENV` production/staging): an unbuildable durable saver raises `CheckpointerUnavailable`; the API lifespan and both ARQ workers (the analysis worker in `_start_crons`, the maintenance worker in `on_startup`) call `verify_checkpointer()` at startup, the preflight refuses a postgres checkpointer whose packages are missing (`checkpointer_unavailable`), and `/api/v1/ready` reports `checkpointer` (`ok` durable; `degraded` memory fallback outside production; `fail` in production; `skipped` for `LANGGRAPH_CHECKPOINT=memory`). Development and tests fall back to memory with the warning.
- **Personal data**: checkpoints can hold a run's rows and figures. Registered as the store `agent_checkpoints` (`docs/kvkk/veri-envanteri-uretilen.md`). Organisation erasure deletes the org's threads inside the erase transaction (`privacy.ephemeral._checkpoints_delete`, failure code `checkpoint_delete_failed`), and also any un-namespaced thread of the org's jobs (`<job_id>...` or `-:<job_id>...`, which the branch wrote for a run without an organisation before 2026-11-27). Retention deletes threads idle for `RETENTION_CHECKPOINT_DAYS` (default 3; 0 keeps) platform-wide, and every thread not namespaced by an organisation whatever its age. No one-off cleanup is needed: the durable store was never in production, and any leftover un-namespaced row on a staging or development database goes at the first retention run. The development SQLite file is not erased.
- **Connections**: each process that builds the saver opens a pool of up to 5 connections on top of the SQLAlchemy pool (`config.py`, capacity note).
- **Tests** `tests/test_checkpointer_postgres.py` (CI job "Migrations on Postgres", fails if skipped): resume in a rebuilt app, tenant isolation, erasure with two tenants, the CEO path writing only org-namespaced rows and erasure leaving none, legacy un-namespaced rows erased and purged, a run without an organisation writing nothing, one thread per run, strict deserialisation, retention, concurrent setup.

## Known advisories and why they are, or are not, reachable

Checked against OSV / the GitHub Advisory Database on 2026-11-23 for every version in `constraints.txt`
(`POST https://api.osv.dev/v1/querybatch` with the 137 pins). Re-run it when the lock changes. The first four rows were
reachable from a company's upload and were fixed by upgrading; the rest are open and are listed so that a change
which makes one of them reachable is noticed in review.

| Package (locked) | Advisories | Status |
|---|---|---|
| `pdfminer.six` 20231228 -> **20251230** | GHSA-wf5f-4jwr-ppcp (CVE-2025-64512, HIGH, fixed 20251107); GHSA-f83h-ghpp-7wcc (CVE-2025-70559, HIGH, fixed 20251230) | **Reachable** (pdfplumber runs on uploaded PDFs, `app/services/ocr_service.py` strategy 2). Fixed. The CMap loader now reads JSON, not pickle; `tests/test_pdf_upload_guard.py` fails if `pickle` returns to `pdfminer.cmapdb` or the version drops below 20251230. |
| `pdfplumber` 0.11.3 -> **0.11.9** | none of its own; pins `pdfminer.six==20251230` | 0.11.9 is the first release that pins a fixed pdfminer (0.11.10 and later need Pillow >= 13, also met now). |
| `Pillow` 12.3.0 -> **13.0.0** | 40+ advisories, all fixed in 13.0.0 (5 CRITICAL: GHSA-332p-7hrc-92wf, GHSA-5x8w-8jj5-q52h, GHSA-8g5g-8vmr-9782, GHSA-v9pv-5gc8-w2m6, GHSA-w889-685w-c8fh; the rest HIGH/MODERATE, mostly TIFF/EPS/GIF/PDF-writer codecs) | **Not reachable from user bytes**: users upload pdf/xlsx/csv/xml only (`upload_service.ALLOWED_EXTENSIONS`), no raw image file is accepted, and the only `Image.open` is on the PNG PyMuPDF has just rendered (`ocr_service._try_tesseract_ocr`, `formats=["PNG"]`, pixel ceiling `MAX_RENDER_PIXELS`). Upgraded anyway: the release only removes APIs the repo does not call, and pdfplumber 0.11.10+ requires it. |
| `weasyprint` 69.0 -> **70.0** | GHSA-jf6q-chmf-3h3v (CVE-2026-55073, MODERATE, SSRF through `write_pdf(xmp_metadata=..., stylesheets=...)` ignoring `url_fetcher`); GHSA-r543-q48m-4c9j (CVE-2026-106443, HIGH, EPS images reach Ghostscript) | The first needs those two `write_pdf` arguments, which no caller passes. The second needs Ghostscript, which the backend image does not install. Reachability of fetching in general was real (company names reached HTML unescaped) and is closed independently: every render passes `app/services/pdf_fetch.deny_fetcher()` (`tests/test_report_render_no_fetch.py`). Fixed by upgrade. |
| `python-jose` 3.5.0 (**removed**), `ecdsa` 0.19.2 (**removed**), `rsa` 4.9.1 (**removed**), `pyasn1` 0.6.5 (**removed**) | CVE-2024-33663 (CRITICAL) and CVE-2026-85394, no fixed release; CVE-2024-23342 (HIGH) in `ecdsa`, pulled in by python-jose only | **Fixed by replacement**: JWTs now go through `PyJWT` 2.15.1 (`app/services/auth.py`), HS256 allow-list only, `exp` and `sub` required. Existing tokens keep validating (`tests/test_jwt_compat.py`). |
| `langchain` 0.2.17 (**removed**), `langchain-core` 0.2.43 -> **1.4.9**, `langchain-text-splitters` 0.2.4 (**removed**), `langsmith` 0.1.147 -> **0.9.8**, `langgraph` 0.1.19 -> **1.2.24**, `langchain-openai` 0.1.25 -> **1.1.9** | 17 distinct advisories on the old set, 8 HIGH/CRITICAL: CVE-2026-45134 (langchain, langsmith), CVE-2026-34070 (`load_prompt` path traversal; langchain-core fixed only in **1.2.22**, the 0.3 line never got it), CVE-2026-44843, CVE-2025-68664 (CRITICAL, `dumps/load` injection), CVE-2025-65106, CVE-2025-6985 (text splitters XXE), GHSA-f4xh-w4cj-qxq8 (langsmith, fixed 0.8.18) | **Fixed by upgrade; none were reachable.** The code imports only `langgraph` (`StateGraph`, `MemorySaver`, `SqliteSaver`, `PostgresSaver`), `langchain_openai` (`ChatOpenAI` in `app/platform/model_gateway.py`, `OpenAIEmbeddings` in `rag_service`) and `langchain_core.messages`; no `langchain` import, prompt template, `load/dumps`, `load_prompt` or splitter, so the `langchain` package and the splitters were dropped. 1.x was unavoidable (0.3.x does not clear CVE-2026-34070). `SqliteSaver` now lives in `langgraph-checkpoint-sqlite` (direct pin). langchain-openai stays on 1.1.x, the newest line that accepts the pinned `openai` 1.109.1; the LOW GHSA-r7w7-9xr2-qq2r (fixed 1.1.14) needs openai 2.x and is a follow-up. langchain-core depends on langsmith, so tracing is locked off in `app/services/telemetry.py`: every tracing switch is forced to `false` at import and `LANGSMITH_ENABLED=true` additionally needs `LANGSMITH_EXTERNAL_TRACING_ACK` (`tests/test_langsmith_lock.py`). |

Defence in depth for uploaded PDFs, independent of any parser version. Every parser of an uploaded PDF's bytes (PyMuPDF text, pdfplumber
tables, the OCR render with Pillow, Tesseract, the e-Belge attachment) runs in a child process (`app/services/pdf_isolation.py`; its code is
`ocr_service.py` and `pdf_embedded.py`, and `tests/test_parser_isolation_fitness.py` fails if any other module imports a parser). The child gets no
secrets, its own process group (killed whole on timeout), `RLIMIT_AS` and `RLIMIT_CPU`, a capped stdout, and a semaphore bounds how many run at once.
Limits are settings: `MAX_UPLOAD_SIZE_MB`, `PDF_MAX_PAGES` (500), `PDF_PARSE_TIMEOUT_SECONDS` (180), `PDF_OCR_SECONDS_PER_PAGE` (30, added per OCR page),
`PDF_CHILD_MEMORY_MB`, `PDF_PARSE_CONCURRENCY`. A refusal, crash or timeout is a visible "PDF okunamadi" that names the limit and what to do, never an empty
success. The XML of an e-Belge is parsed by `app.core.xml_safety` (stdlib parser, DTD and ENTITY refused before parsing; refused again inside the child).

Spreadsheets are the same class of risk: an .xlsx is a zip of XML, so a few kilobytes can inflate to gigabytes or declare entities that expand. openpyxl,
`zipfile` and the csv module read uploaded bytes only in `app/services/sheet_child.py` (child process, started by `sheet_isolation`; same `run_worker`
as the PDF child; `tests/test_parser_isolation_fitness.py` fails if `openpyxl`, `xlrd`, `read_excel` or `load_workbook` appear anywhere else). The child caps
the zip's member count and total uncompressed size (from the zip directory and again while reading), rows, columns and cells, runs openpyxl with
`read_only=True, data_only=True`, and refuses to run unless `defusedxml` is active (`defusedxml==0.7.1`, direct dependency; openpyxl uses it automatically
when importable). A legacy `.xls` is read with `xlrd==2.0.1` (direct dependency, `formatting_info=False`: no macros, no formatting, no formulas evaluated) in the same child and under the same caps. Settings and sizing: `docs/ops/parser-sizing.md`.

## Frontend

`frontend/package-lock.json` is committed and every install uses `npm ci`. The ranges in `package.json` (`^`) are resolved by the lock; update with `npm install <pkg>@<version>` and commit both files.
