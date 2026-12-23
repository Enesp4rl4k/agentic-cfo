# Configuration reference

The authoritative list of every variable the application reads, checked against the code by
`backend/tests/test_configuration_docs.py`: a setting added to `backend/app/config.py` without a row
below, or a row without a setting, fails that test. `.env.example` is held to the same list.

Where a variable is read:

* **Settings** (section 1): `backend/app/config.py`, read from the process environment and from a
  `.env` file in the working directory. Variable name = field name in upper case.
* **Process environment only** (section 2): read with `os.environ` / `os.getenv`, so a value that exists
  only in a `.env` file does not reach it. With `docker compose` and `env_file:` the file becomes the
  process environment, which is why the compose stack works.
* **Frontend and compose** (section 3): not read by the backend.

Production means `USE_SQLITE=false`, or `APP_ENV` set to `production` or `staging`
(`backend/app/core/preflight.py`). **`APP_ENV` is required whenever the database is Postgres** (FATAL
`app_env_missing` / `app_env_unknown` otherwise): `production`, `prod`, `staging`, `demo`, `development`, `dev`,
`ci` or `test`. A host that forgot it would otherwise run in "warnings only" mode. Outside production a FATAL finding is logged as a warning, so a laptop
is never blocked. WARN findings are logged in every mode.

**Helm chart.** `helm/agentic-cfo` sets `APP_ENV=production`, derives `FRONTEND_URL` / `BRAND_APP_URL` from the ingress host and
requires `config.privacyNoticeUrl` and `config.termsUrl` (`helm template` fails without them). The chart is **not** kept
complete for the preflight: it still offers no way to set `ERASURE_PSEUDONYM_SECRET`, a mail sender, `PLATFORM_OPERATOR_EMAILS`
or `SUPPORT_CONTACT`, and its deploy step in `.github/workflows/k8s-deploy.yml` is commented out. Run the preflight against the
rendered environment before trusting a Helm deploy; the supported path is `docker-compose.prod.yml`.

## Minimal production configuration

The smallest `.env` that starts `docker-compose.prod.yml` in production mode and passes the preflight. It is not a
guess: the CI job `Production stack (compose)` (`.github/workflows/stack.yml`, `scripts/stack-ci.sh env`) builds exactly
this list from `.env.example` on a clean runner, starts the stack with it and fails if this page or
[first-deploy-checklist.md](first-deploy-checklist.md) stops naming one of the keys. Everything else in `.env.example` has
a safe default or only produces a WARN.

| Key | Why it is needed | Without it |
|---|---|---|
| `APP_DOMAIN`, `API_DOMAIN`, `ACME_EMAIL` | the two public hostnames and the certificate account | compose refuses to start (`${VAR:?}`) |
| `POSTGRES_PASSWORD` | the database OWNER's password (migrations, backup); given to the `migrate` job only | Postgres does not initialise; the preflight refuses `changeme` |
| `POSTGRES_APP_PASSWORD` | the password of the DML-only role the services connect as (`POSTGRES_APP_USER`, default `aicfo_app`) | compose refuses to start (`${VAR:?}`) |
| `REDIS_PASSWORD` | Redis `requirepass`; the services read it as a setting that is added to `REDIS_URL` (use hex: it becomes part of a URL) | compose refuses to start; FATAL `redis_no_password` if a service's `REDIS_URL` has none |
| `BACKEND_SECRET_KEY` | signs sessions; at least 32 random characters | FATAL `secret_placeholder` / `secret_short` |
| `NEXTAUTH_SECRET` | the frontend's session secret (also read by the backend's preflight) | compose refuses to start; FATAL `nextauth_placeholder` for the template value |
| `ERASURE_PSEUDONYM_SECRET` | its own random value, set once, never rotated | FATAL `no_pseudonym_secret` |
| `PRIVACY_NOTICE_URL`, `TERMS_URL` | public `https` links of the published texts | FATAL `no_notice_url` |
| `SMTP_USER`, `SMTP_PASSWORD` | the mail sender: registration is invite-only and the invitation is e-mailed | FATAL `mail_required_no_sender` |
| `SMTP_HOST`, `NOTIFICATION_FROM` | the provider's endpoint and the From address (not checked by the preflight; the defaults are `smtp.gmail.com` and an address that is not yours) | mail goes to the wrong place or lands in spam |

`APP_ENV` is set by the compose file (`production`). The compose file also sets the database host, Redis, the public URLs
(from the two domains), `SCHEDULER_PROCESS=worker`, `TRUSTED_PROXY_COUNT=1`; values for those in `.env` are ignored.
`OPENAI_API_KEY`, `SENTRY_DSN`, `FIELD_ENCRYPTION_KEY`, `PLATFORM_OPERATOR_EMAILS`, `SUPPORT_CONTACT` are WARN-level: the stack
starts without them, the pilot should not.

## What startup does

1. `Settings.validate_production_security()` (existing): insecure default secret, field encryption on
   without a key, inline job fallback on Postgres.
2. `app.core.preflight.enforce_or_exit()` (`backend/app/main.py` for the API, `backend/app/worker.py` for the
   ARQ worker: both process types run the same preflight): the rules in the "Caught at startup"
   column. In production any FATAL finding exits with status 1 and names every cause; WARN findings are
   logged at WARNING and returned.
3. `python -m app.core.preflight --db` runs the same checks and compares the database's Alembic revision
   with the code's single head (exit 1 on `behind`, `ahead`, `unknown`). Run it after `alembic upgrade
   head` in a deploy; the API reports the same comparison on `/api/v1/ready`.

## 1. Settings

<!-- settings-table-start -->
| Variable | Default | In production | Caught at startup | Note |
|---|---|---|---|---|
| `BRAND_NAME` | `Tiphys` | optional | - |  |
| `BRAND_DOMAIN` | (empty) | optional | - |  |
| `BRAND_APP_URL` | `http://localhost:3000` | REQUIRED | FATAL if localhost (APP_ENV production/staging), else WARN | public app URL (links, KVKK texts) |
| `BRAND_CONTACT_EMAIL` | (empty) | recommended | - | shown to users; empty = shown as unconfigured |
| `BRAND_PRIVACY_EMAIL` | (empty) | recommended | - | KVKK texts; empty = unconfigured |
| `BRAND_DPO_EMAIL` | (empty) | recommended | - | KVKK texts; empty = unconfigured |
| `OPENAI_API_KEY` | `llm-placeholder-dev` | recommended | WARN if placeholder | any OpenAI-compatible key; without it chat and narrative answer 503 |
| `RADAR_BALANCE_STALE_AFTER_DAYS` | 7 | optional | - |  |
| `RADAR_HELD_MATERIAL_RATIO` | 0.1 | optional | - |  |
| `POSTGRES_HOST` | `localhost` | optional | - |  |
| `POSTGRES_PORT` | 5432 | optional | - |  |
| `POSTGRES_DB` | `aicfo` | optional | - |  |
| `POSTGRES_USER` | `aicfo` | optional | - |  |
| `POSTGRES_PASSWORD` | `changeme` | REQUIRED | FATAL if empty or `changeme` | or DATABASE_URL_OVERRIDE; never `changeme` |
| `POSTGRES_SSLMODE` | (empty) | optional | validated against the known modes |  |
| `DATABASE_URL_OVERRIDE` | (empty) | optional | FATAL if it carries `:changeme@` |  |
| `REDIS_URL` | `redis://localhost:6379/0` | REQUIRED | `redis_no_password` (FATAL when `REDIS_REQUIRE_PASSWORD`, else WARN) | queue, locks, rate limits; `redis://:<password>@host:6379/0` |
| `REDIS_PASSWORD` | (empty) | `docker-compose.prod.yml` requires it | added to `REDIS_URL` when that carries no password (hex only) | also Redis `requirepass` in compose |
| `DB_REQUIRE_LEAST_PRIVILEGE` | `false` | `true` in `docker-compose.prod.yml` | `preflight --db`: `db_role_too_privileged` (FATAL when true, else WARN) when the connecting role is a superuser, can create databases/roles or can CREATE in `public` | the `migrate` job sets `false`: it is the owner. runbook §7 |
| `REDIS_REQUIRE_PASSWORD` | `false` | `true` in `docker-compose.prod.yml` | makes `redis_no_password` FATAL | the Helm/k8s manifests have no Redis password yet, so the default only warns |
| `ARQ_ANALYSIS_QUEUE_NAME` | `arq:queue:analysis` | optional | - |  |
| `ARQ_PRODUCER_CONN_RETRIES` | 1 | optional | - |  |
| `ARQ_MAINTENANCE_QUEUE_NAME` | `arq:queue:maintenance` | optional | - |  |
| `ARQ_ANALYSIS_MAX_JOBS` | 10 | optional | - |  |
| `ARQ_MAINTENANCE_MAX_JOBS` | 3 | optional | - |  |
| `BACKEND_SECRET_KEY` | `dev-secret-change-in-production` | REQUIRED | FATAL if placeholder, default or < 32 chars | random, >= 32 chars; also signs JWTs |
| `BACKEND_CORS_ORIGINS` | `http://localhost:3000,http://localhost:3001,http://localhost:3002` | REQUIRED | FATAL `*`; WARN localhost or http:// | exactly the public app origin(s), https |
| `BACKEND_URL` | `http://localhost:8000` | REQUIRED | WARN if localhost | public API URL (OAuth callbacks) |
| `FRONTEND_URL` | `http://localhost:3000` | REQUIRED | FATAL if localhost (APP_ENV production/staging), else WARN | public app URL; every e-mailed link is built from it |
| `AZURE_TENANT_ID` | (empty) | optional | - |  |
| `AZURE_CLIENT_ID` | (empty) | optional | - |  |
| `AZURE_CLIENT_SECRET` | (empty) | optional | - |  |
| `GOOGLE_CLIENT_ID` | (empty) | optional | - |  |
| `GOOGLE_CLIENT_SECRET` | (empty) | optional | - |  |
| `GITHUB_CLIENT_ID` | (empty) | optional | - |  |
| `GITHUB_CLIENT_SECRET` | (empty) | optional | - |  |
| `FIELD_ENCRYPTION_KEY` | (empty) | recommended | WARN if empty | Fernet key for connector secrets; set before the first connector, never rotate casually |
| `FIELD_ENCRYPTION_ENABLED` | False | optional | FATAL without FIELD_ENCRYPTION_KEY |  |
| `OPENBANKING_AKBANK_CLIENT_ID` | (empty) | optional | - |  |
| `OPENBANKING_AKBANK_CLIENT_SECRET` | (empty) | optional | - |  |
| `OPENBANKING_GARANTI_CLIENT_ID` | (empty) | optional | - |  |
| `OPENBANKING_GARANTI_CLIENT_SECRET` | (empty) | optional | - |  |
| `OPENBANKING_ISBANK_CLIENT_ID` | (empty) | optional | - |  |
| `OPENBANKING_ISBANK_CLIENT_SECRET` | (empty) | optional | - |  |
| `OPENBANKING_YAPIKREDI_CLIENT_ID` | (empty) | optional | - |  |
| `OPENBANKING_YAPIKREDI_CLIENT_SECRET` | (empty) | optional | - |  |
| `SHOPIFY_SHOP_DOMAIN` | (empty) | optional | - |  |
| `SHOPIFY_ACCESS_TOKEN` | (empty) | optional | - |  |
| `TRENDYOL_SUPPLIER_ID` | (empty) | optional | - |  |
| `TRENDYOL_API_KEY` | (empty) | optional | - |  |
| `TRENDYOL_API_SECRET` | (empty) | optional | - |  |
| `GOOGLE_SHEETS_SERVICE_ACCOUNT` | (empty) | optional | - |  |
| `SLACK_WEBHOOK_URL` | (empty) | optional | - |  |
| `TEAMS_WEBHOOK_URL` | (empty) | optional | - |  |
| `CUSTOM_WEBHOOK_URL` | (empty) | optional | - |  |
| `WHATSAPP_PHONE_NUMBER_ID` | (empty) | optional | - |  |
| `WHATSAPP_ACCESS_TOKEN` | (empty) | optional | - |  |
| `WHATSAPP_API_VERSION` | `v19.0` | optional | - |  |
| `TWILIO_ACCOUNT_SID` | (empty) | optional | - |  |
| `TWILIO_AUTH_TOKEN` | (empty) | optional | - |  |
| `TWILIO_WHATSAPP_FROM` | (empty) | optional | - |  |
| `WHATSAPP_VERIFY_TOKEN` | (empty) | optional | FATAL if set to the old public default `agentic-cfo-verify` and WhatsApp is configured | no default since #133: unset disables the WhatsApp webhook |
| `SLACK_BOT_TOKEN` | (empty) | optional | - |  |
| `SLACK_SIGNING_SECRET` | (empty) | optional | - |  |
| `WHATSAPP_APP_SECRET` | (empty) | optional | - |  |
| `EMAIL_INGEST_DOMAIN` | (empty) | optional | - |  |
| `EMAIL_INBOUND_SECRET` | (empty) | optional | - |  |
| `PARASUT_CLIENT_ID` | (empty) | optional | - |  |
| `PARASUT_CLIENT_SECRET` | (empty) | optional | - |  |
| `SMTP_HOST` | `smtp.gmail.com` | recommended | - | mail sender; the default is smtp.gmail.com |
| `SMTP_PORT` | 587 | optional | - |  |
| `SMTP_USER` | (empty) | REQUIRED in production | FATAL `mail_required_no_sender` when APP_ENV is production/staging and REGISTRATION_MODE is `invite_only` (the default) or verification is required; WARN elsewhere | without it no invite, reset, verification or briefing mail leaves, and nobody could ever register; a deployment without mail must set `REGISTRATION_MODE=open` and `EMAIL_VERIFICATION_REQUIRED=false` knowingly |
| `SMTP_PASSWORD` | (empty) | REQUIRED in production | same as `SMTP_USER` (both must be set) | see SMTP_USER |
| `NOTIFICATION_FROM` | `noreply@aicfo.app` | recommended | - | From address; its domain needs SPF and DKIM (docs/ops/mail.md). The display name is `BRAND_NAME` ("Tiphys") unless the value already has one ("Ad <adres>"); the language of a mail is the organisation locale, Turkish by default |
| `OUTBOX_TRANSPORT` | `auto` | optional | WARN if `noop`; FATAL with APP_ENV production/staging when REGISTRATION_MODE=invite_only or verification is required | `noop` means no mail leaves the process |
| `OUTBOX_KICK_ON_ENQUEUE` | True | optional | - |  |
| `MONDAY_EMAIL_ENABLED` | False | optional | - | The short Monday e-mail (Monday 08:00 Europe/Istanbul). Each person must also opt in, and no store for that choice exists yet, so `true` alone sends nothing |
| `EMAIL_VERIFICATION_REQUIRED` | True | recommended | FATAL with APP_ENV production/staging when no mail sender is configured (else WARN) | true needs a working mail sender |
| `EMAIL_VERIFICATION_EXPIRE_HOURS` | 48 | optional | - |  |
| `TRUSTED_PROXY_COUNT` | 0 | recommended | WARN if neither it nor the CIDRs are set | 1 behind Caddy; or use TRUSTED_PROXY_CIDRS |
| `TRUSTED_PROXY_CIDRS` | (empty) | recommended | WARN if neither it nor the count is set | the proxy's network, instead of the count |
| `PASSWORD_RESET_EXPIRE_MINUTES` | 30 | optional | - |  |
| `PASSWORD_RESET_PER_EMAIL_PER_HOUR` | 3 | optional | - |  |
| `AUTH_MAIL_COOLDOWN_MINUTES` | 15 | optional | - |  |
| `PASSWORD_RESET_RESPONSE_FLOOR_SECONDS` | 0.5 | optional | - |  |
| `TCMB_API_KEY` | (empty) | optional | - |  |
| `GIB_VKN` | (empty) | optional | - |  |
| `GIB_USERNAME` | (empty) | optional | - |  |
| `GIB_PASSWORD` | (empty) | optional | - |  |
| `GIB_SANDBOX` | True | optional | - |  |
| `GIB_EDEFTER_ENV` | `test` | optional | - |  |
| `AKBANK_CLIENT_ID` | (empty) | optional | - |  |
| `AKBANK_CLIENT_SECRET` | (empty) | optional | - |  |
| `GARANTI_CLIENT_ID` | (empty) | optional | - |  |
| `GARANTI_CLIENT_SECRET` | (empty) | optional | - |  |
| `OPEN_BANKING_SANDBOX` | True | optional | - |  |
| `OPEN_BANKING_REDIRECT_URI` | `http://localhost:8000/api/v1/open-banking/callback` | optional | - |  |
| `STORAGE_BACKEND` | `local` | optional | - |  |
| `STORAGE_LOCAL_PATH` | `./uploads` | optional | - |  |
| `ORG_ERASURE_HARD_DELETE_ENABLED` | False | optional | - |  |
| `ERASURE_COOLING_OFF_DAYS` | 7 | optional | - | KVKK erasure: days between the owner's confirmation and the destructive step (0 = immediately); the owner can cancel until then |
| `DATA_EXPORT_TTL_HOURS` | 24 | optional | - | Company export: hours a finished bundle can be downloaded before it is deleted |
| `DATA_EXPORT_MAX_MB` | 500 | optional | - | Company export: size bound in MB; uploaded files that would exceed it are listed as omitted in the manifest |
| `RETENTION_DRY_RUN` | True | optional, but set it to `false` in production once the first report is reviewed | WARNING (`retention_dry_run`) when production runs with it true; never fatal, so a first deploy is not stopped | Retention job: true (the default) only COUNTS the dry-run purges (outbox bodies, notifications, alert history, expired tokens and invitations, audit-log addresses, temporal-analysis events past `RETENTION_TEMPORAL_DAYS`, raw uploads when `RETENTION_UPLOAD_DAYS` > 0): those periods are NOT in effect until it is false. The always-enforced purges (LangGraph checkpoints after `RETENTION_CHECKPOINT_DAYS`, orphaned checkpoint threads, erasure leftovers) delete whatever it says. Each run logs `retention report: store=<key> due=<n> action=deleted|counted` and writes `retention_runs`; the operator view of `/api/v1/ready` shows the last report. Turn dry-run off after reviewing the first dry-run report (docs/ops/first-deploy-checklist.md section 7) |
| `RETENTION_UPLOAD_DAYS` | 0 | optional | - | Retention: days after which a processed upload's raw file, raw text and text chunks are removed (0 = keep; Turkish accounting-record periods are an open lawyer question) |
| `RETENTION_OUTBOX_BODY_DAYS` | 90 | optional | - | Retention: days after delivery that a sent outbox message's body is removed (recipient, status and times stay) |
| `RETENTION_TOKEN_DAYS` | 30 | optional | - | Retention: days after expiry that password-reset, verification tokens and spent or expired invitations are deleted |
| `RETENTION_AUDIT_IP_DAYS` | 365 | optional | - | Retention: days after which an audit-log row's IP address is truncated and its browser string removed (the row stays) |
| `RETENTION_CHECKPOINT_DAYS` | 3 | optional | - | Retention: days after an agent run's last checkpoint that its LangGraph checkpoints (agent state with real names restored, may hold company data; nothing reads them back) are deleted; 0 keeps them. ALWAYS ENFORCED: deleted whatever `RETENTION_DRY_RUN` says. Threads not namespaced by an organisation, and threads of an organisation erased or gone, are deleted at every run whatever this says. PostgreSQL only |
| `RETENTION_TEMPORAL_DAYS` | 730 | optional | - | Retention: days after which a temporal-analysis event (`temporal_analysis_events`: agent, period, metrics = financial figures, narrative = may name a counterparty; written only by `POST /temporal/record` and `POST /advanced/temporal/auto-record`) is deleted, by its `recorded_at`. 730 days = 24 months: the longest history any reader asks for (the trend window is at most 24 monthly periods; history and the health timeline read the newest 12 by default). 0 keeps them. Counted only while `RETENTION_DRY_RUN` is true (a reader depends on it, so the operator reviews the first report). The Redis copy lives at most 180 days anyway |
| `RETENTION_NOTIFICATION_DAYS` | 180 | optional | - | Retention: days after which in-app notifications are deleted |
| `RETENTION_ALERT_HISTORY_DAYS` | 365 | optional | - | Retention: days after which alert history rows are deleted |
| `PRIVACY_NOTICE_VERSION` | `taslak-1` | optional | - | Version of the privacy notice a person must have accepted; change it to ask everyone again (the text is the owner's documents, linked) |
| `TERMS_VERSION` | `taslak-1` | optional | - | Version of the terms of use a person must have accepted |
| `PRIVACY_NOTICE_URL` | (empty) | REQUIRED in production | FATAL when `APP_ENV` is production/staging and unset (warning elsewhere) | Where the privacy notice text lives (an absolute `https` link with a host; `http` is accepted only outside production; the product does not hold legal text). The sign-in prompt asks people to accept it, so it must be openable. Malformed (`TBD`, `x`, a relative path, `javascript:`) counts as unset |
| `TERMS_URL` | (empty) | REQUIRED in production | FATAL when `APP_ENV` is production/staging and unset (warning elsewhere) | Where the terms of use live (a link); same rule |
| `ERASURE_PSEUDONYM_SECRET` | (unset) | REQUIRED in production | FATAL when `APP_ENV` is production/staging and unset (warning elsewhere) | KVKK member erasure: key of the HMAC behind the stable `member-<hex>` pseudonym. Its own random value (`openssl rand -hex 32`), set once and never rotated (rotating changes the handle of people erased afterwards); empty falls back to `BACKEND_SECRET_KEY`, which does rotate |
| `LLM_MODEL` | `deepseek-chat` | optional | - |  |
| `LLM_MODEL_CHEAP` | (unset) | optional | - |  |
| `LLM_MODEL_STRONG` | (unset) | optional | - |  |
| `LLM_MODEL_PRICES` | {} | optional | - |  |
| `LLM_TEMPERATURE` | 0.0 | optional | - |  |
| `LLM_MAX_TOKENS` | 16384 | optional | - |  |
| `LLM_BASE_URL` | `https://api.deepseek.com` | optional | - |  |
| `LLM_DATA_MODE` | `off` | recommended to decide | WARN in production when `raw` and the provider is not local | what may leave for the provider (`LLM_BASE_URL`): `off` no LLM and no embedding call at all (the deterministic paths only), `masked` identifiers (IBAN, TCKN, VKN, card, phone, e-mail, plate) and the names the books hold are replaced by placeholders first and restored in the reply, `raw` the text goes as it is (explicit choice only). A company's owner may tighten it (`PUT /privacy/ai-data-mode`), see `LLM_ORG_MAY_RELAX`. Embeddings obey the same mode. See `docs/kvkk/yapay-zeka-veri-akisi.md` |
| `LLM_DOCUMENT_TEXT` | `allow` | optional | - | `never`: no uploaded-document text is sent in any mode; extraction uses the deterministic parsers and the upload outcome says the AI step was skipped |
| `REASONING_LOOP_ENABLED` | False | optional | WARNING (`reasoning_loop_enabled`) when production runs with it true; never fatal | EXPERIMENTAL. the chat's Think, Plan, Act, Synthesize loop (`POST /chat` with `use_reasoning=true`). Off: `use_reasoning` is ignored, the chat answers directly and the reply says so (`reasoning_note`). On: at most 6 model calls per question (think, plan, up to 3 act steps, synthesize), each through the gateway (mode, masking, budget, audit row): up to 6 billed calls per request, so leave it off unless that cost is decided |
| `REASONING_LOOP_TIMEOUT_SECONDS` | 60.0 | optional | - | the whole reasoning loop's time limit; past it the answer is the labelled template ("Yapay zekâ adımı süre sınırını aştı") and an `llm_call_logs` row (`reasoning_loop.loop`, `TimeoutError:loop_timeout`) is written |
| `LLM_ORG_MAY_RELAX` | False | optional | - | `true`: a company's owner may choose a MORE permissive mode than `LLM_DATA_MODE` (masked to raw). Default `false`: `LLM_DATA_MODE` is the operator's ceiling and an owner can only tighten it |
| `LLM_BUDGET_ORG_DAILY_TOKENS` | 300000 | optional | - | tokens (prompt + completion) one company may use per business day (Europe/Istanbul) through the Model Gateway; past it the AI step is skipped and the deterministic fallback answers, 'bugünkü yapay zekâ kotası doldu'. Counted in Redis (shared by all workers); if Redis is expected and unreachable the AI step is refused, never unlimited |
| `LLM_BUDGET_ORG_MONTHLY_TOKENS` | 3000000 | optional | - | the same, per business month, per company |
| `LLM_BUDGET_GUEST_DAILY_TOKENS` | 60000 | optional | - | the daily cap of a demo guest workspace (`Organization.is_demo_guest`); calls with no company known share one bucket on the guest caps |
| `LLM_BUDGET_GUEST_MONTHLY_TOKENS` | 300000 | optional | - | the monthly cap of a demo guest workspace |
| `LLM_BUDGET_GUEST_POOL_DAILY_TOKENS` | 1000000 | optional | - | the combined daily ceiling of ALL demo guest workspaces and of calls with no company known; must stay BELOW the global ceiling (at or above it the preflight refuses to start: **FATAL `llm_budget_guest_pool_not_below_global`**), so guests can never switch the AI off for real companies (past it only guests lose the AI step: 'demo kullanımının bugünkü yapay zekâ kapasitesi doldu') |
| `LLM_BUDGET_GLOBAL_DAILY_TOKENS` | 5000000 | optional | - | kill-switch: tokens all companies together may use per business day; past it every AI step is skipped until the next business day |
| `PLATFORM_OPERATOR_EMAILS` | (empty) | recommended | WARN if empty | who can mint pilot invites and break-glass an IP allow-list |
| `SUPPORT_CONTACT` | (empty) | recommended | WARN if empty | named in the lock-out message and on the invite-only sign-up page ("ask here for an invitation") |
| `REGISTRATION_MODE` | `invite_only` | REQUIRED to decide | FATAL with APP_ENV production/staging when `invite_only` and no mail sender | `open` anyone, `invite_only` a pilot or organisation invite, `closed` as invite_only but a pilot invite no longer creates a company. Governs `/auth/register`, SSO sign-up and `/org/create` |
| `PILOT_INVITE_EXPIRE_DAYS` | 14 | optional | - | lifetime of a pilot invitation link |
| `PILOT_UPLOADS_PER_MONTH` | 100 | optional | - | monthly upload allowance of a company created by a pilot invite (plan `pilot`); -1 = unlimited |
| `OPERATOR_ALERT_COOLDOWN_MINUTES` | 360 | optional | - | one alert code and subject goes to the operators once per this window |
| `JOB_FAILURE_ALERT_AFTER` | 3 | optional | - | a scheduled job (company and period) that failed this many times alerts the operators; retries stop after 5 |
| `OUTBOX_FAILURE_ALERT_THRESHOLD` | 5 | optional | - | failed outbox rows to one destination in 24 hours that alert the operators |
| `OPS_REPORT_TOKEN` | (empty) | recommended | - | shared secret of `POST /platform/ops/backup-report` (header `X-Ops-Token`); empty = the endpoint answers 404 and backups are not monitored |
| `BACKUP_MAX_AGE_HOURS` | 30 | optional | - | with `OPS_REPORT_TOKEN` set: no successful backup report for this long alerts the operators |
| `MAX_UPLOAD_SIZE_MB` | 10 | optional | - |  |
| `PDF_MAX_PAGES` | 500 | optional | - | Pages an uploaded PDF may have; more is refused with a message that says so and asks for a shorter period. |
| `PDF_PARSE_TIMEOUT_SECONDS` | 180 | optional | - | Time the child process may spend reading one PDF's text; past it the child's process group is killed and the upload is refused as unreadable. |
| `PDF_OCR_SECONDS_PER_PAGE` | 30 | optional | - | Extra time per page that needs OCR (a scanned statement), and the Tesseract timeout for that page. A 400-page scan is not refused for being long. |
| `PDF_CHILD_MEMORY_MB` | 1536 | optional | - | Address-space limit (`RLIMIT_AS`) of a PDF parser child on Linux: a generous BACKSTOP above its measured peak (it counts address space, not resident memory, and Tesseract inherits it). The CPU limit is twice the text timeout. A child that hits it is a visible "bellek sınırını aştı" refusal. Measurements and rule: `docs/ops/parser-sizing.md`. |
| `PARSE_CHILD_RSS_MB` | 800 | optional | FATAL in production (api/worker only) if >= the container limit; WARN if it x `PDF_PARSE_CONCURRENCY` x processes exceeds it | Resident memory one parser child (with its Tesseract) may use: measured peak x headroom. **Enforced** by the parent (polls `/proc` a few times a second; over it the child's process group is killed and the upload is refused with the memory message). The sizing rule uses this, not `PDF_CHILD_MEMORY_MB`. |
| `PDF_PARSE_CONCURRENCY` | 1 | optional | - | Parser children (PDF and spreadsheet share the slots) running at once **per process**; the rest wait up to `PARSE_QUEUE_WAIT_SECONDS`. |
| `PARSE_PROCESS_COUNT` | 2 | optional | - | API worker processes in this container (`uvicorn --workers`; an arq worker container has 1). Used only for the memory-sizing check. |
| `PARSE_QUEUE_WAIT_SECONDS` | 60 | optional | - | How long an upload waits for a free parser slot before it is refused with "Sistem yoğun, tekrar deneyin". |
| `SHEET_PARSE_TIMEOUT_SECONDS` | 90 | optional | - | Time the child may spend reading one .xlsx or CSV; past it the group is killed and the upload is refused with a message that says so. |
| `SHEET_CHILD_MEMORY_MB` | 512 | optional | - | `RLIMIT_AS` of a spreadsheet/CSV child on Linux (measured peak about 110 MB for 600 000 cells). |
| `SHEET_MAX_UNCOMPRESSED_MB` | 128 | optional | - | Total uncompressed size of an .xlsx's zip members: checked from the zip directory before reading and counted again while reading. Over it: refused (zip-bomb defence). |
| `SHEET_MAX_ZIP_MEMBERS` | 500 | optional | - | Most parts an .xlsx zip may hold. |
| `SHEET_MAX_ROWS` | 200000 | optional | - | Most rows in one sheet (or CSV). More is refused, never truncated. |
| `UPLOAD_ZIP_MAX_UNCOMPRESSED_MB` | 200 | optional | - | Upload door (before anything is stored): most total uncompressed size of the members of a zip-based upload (.xlsx, .xlsm, .docx, .zip), judged from the zip directory. Over it: refused with a 413. |
| `UPLOAD_ZIP_MAX_MEMBER_MB` | 100 | optional | - | Upload door: most uncompressed size of any single zip member. |
| `UPLOAD_ZIP_MAX_RATIO` | 100 | optional | - | Upload door: highest uncompressed:compressed ratio of a zip member above `UPLOAD_ZIP_RATIO_MIN_MB` (zip-bomb defence). |
| `UPLOAD_ZIP_RATIO_MIN_MB` | 1 | optional | - | Upload door: members below this size are not judged by ratio. |
| `UPLOAD_ZIP_MAX_MEMBERS` | 2000 | optional | - | Upload door: most members in a zip-based upload. A nested archive is always refused. |
| `UPLOAD_MAX_PDF_PAGES` | 200 | optional | - | Upload door: most pages of an uploaded PDF, counted by a byte scan or an isolated child; the parser keeps `PDF_MAX_PAGES`. |
| `UPLOAD_MAX_ROWS` | 200000 | optional | - | Upload door: most rows of an uploaded CSV, or of an .xlsx sheet's declared dimension; the parser keeps `SHEET_MAX_ROWS`. |
| `SHEET_MAX_COLUMNS` | 256 | optional | - | Most columns in a row once empty trailing cells are dropped. |
| `SHEET_MAX_CELLS` | 1000000 | optional | - | Most cells in one file. |
| `SHEET_MAX_CSV_LINE_CHARS` | 100000 | optional | - | Longest line a CSV may have. |
| `AUTO_ENQUEUE_ANALYSIS_ON_UPLOAD` | True | optional | - |  |
| `ALLOW_INLINE_JOB_FALLBACK` | (unset) | optional | FATAL on Postgres |  |
| `AGENT_AUTO_PROCEED_MIN_CONFIDENCE` | 0.8 | optional | - |  |
| `RAG_BACKFILL_ENABLED` | True | optional | - |  |
| `RAG_BACKFILL_LOOKBACK_DAYS` | 14 | optional | - |  |
| `RAG_EMBEDDING_ENABLED` | True | optional | - |  |
| `RAG_EMBEDDING_MODEL` | `text-embedding-3-small` | optional | - |  |
| `RAG_EMBEDDING_DIMENSIONS` | 1536 | optional | - |  |
| `JOB_LEASE_SECONDS` | 900 | optional | - |  |
| `STALE_PENDING_MINUTES` | 60 | optional | - |  |
| `STALE_AGENT_RUN_MINUTES` | 30 | optional | - |  |
| `REAPER_ENABLED` | True | optional | - |  |
| `SCHEDULER_ENABLED` | True | optional | - | kill switch: `false` starts no APScheduler cron anywhere |
| `SCHEDULER_PROCESS` | `api` | REQUIRED = `worker` on the compose stack (the stack sets it) | - | `api` or `worker` (anything else is refused at config load). Names the ONE process type that runs the APScheduler crons: `api` = every API process (dev without a worker); `worker` = only the arq analysis worker (`worker.WorkerSettings`), never the API or the maintenance worker. With `worker`, no worker running means no crons: the readiness `scheduler` check (`no_recent_outbox_pass`) reports it. `SCHEDULER_ENABLED=false` wins over both. Every cron also holds a Redis lock, so replicas of the owner never double-run a tick |
| `SSE_MAX_CONNECTIONS` | 50 | optional | - |  |
| `DB_POOL_SIZE` | 20 | optional | - |  |
| `DB_MAX_OVERFLOW` | 10 | optional | - |  |
| `DB_STATEMENT_TIMEOUT_MS` | 30000 | optional | - | Postgres `statement_timeout` (ms) on the API process's connections; `0` = off. SQLite ignores it. Alembic, `pg_dump`/restore and the LangGraph saver use their own connections and are not limited |
| `DB_LOCK_TIMEOUT_MS` | 5000 | optional | - | Postgres `lock_timeout` (ms) on the API process's connections; `0` = off |
| `WORKER_DB_STATEMENT_TIMEOUT_MS` | 0 | optional | - | Same limit for the ARQ workers (analysis and maintenance) and the crons that run in them; off by default because analyses, backfills and retention run long legitimate statements |
| `WORKER_DB_LOCK_TIMEOUT_MS` | 0 | optional | - | Same, for lock waits in the workers |
| `ALLOWED_HOSTS` | (empty) | REQUIRED in production | FATAL `allowed_hosts_missing` with APP_ENV=production or staging; WARN otherwise | Comma-separated `Host` values the API answers to (Starlette `TrustedHostMiddleware`; others get 400). Empty = no check (development, tests). Include the public API host and the hosts health checks use: the compose stack sets `API_DOMAIN,localhost,127.0.0.1,backend`; Kubernetes probes send `Host: localhost` |
| `LOGIN_GUARD_ENABLED` | True | optional | - | Failed sign-in counter, temporary lockout and alerts on `/auth/login` (`services/login_guard.py`); `false` turns all of it off |
| `LOGIN_LOCK_THRESHOLD` | 10 | optional | - | Failed sign-ins for one address inside the window that lock it |
| `LOGIN_FAILURE_WINDOW_MINUTES` | 15 | optional | - | Window (minutes) in which failures are counted, also for the operator alert |
| `LOGIN_LOCK_MINUTES` | 15 | optional | - | How long a locked address is refused (generic 401 + `Retry-After`); expires on its own |
| `LOGIN_FAILURE_ALERT_THRESHOLD` | 50 | optional | - | Failed sign-ins system-wide inside the window that e-mail the operators (once per window) |
| `CHECKPOINT_SQLITE_PATH` | `./langgraph_checkpoints.sqlite` | optional | - |  |
| `AGENT_MEMORY_SQLITE_PATH` | `./agent_memory.db` | optional | - | Development/pilot SQLite agent-memory file (the local pilot keeps it in its own data folder). |
| `LOCAL_PILOT_MODE` | `false` | never in production | - | Local pilot on one computer only: open sign-up, no verification e-mail, pilot plan. Refused (FATAL `local_pilot_unsafe`) unless SQLite, not production/staging and `LOCAL_PILOT_BIND` is loopback. See docs/ops/yerel-pilot.md. |
| `LOCAL_PILOT_BIND` | empty | local pilot only | - | Loopback address (127.0.0.1 / ::1) the pilot is bound to; the pilot mode is refused without it. |
| `USE_SQLITE` | True | REQUIRED | FATAL with APP_ENV=production or staging | must be `false` |
| `SQLITE_BUSY_TIMEOUT_SEC` | 15.0 | optional | - |  |
| `DEMO_MODE` | `False` | optional | FATAL with APP_ENV production/staging, else WARN | never on where real companies sign in |
| `DEMO_COMPANY_NAME` | `Örnek Ticaret A.Ş.` | optional | - |  |
| `DEMO_GUEST_TTL_HOURS` | 24 | optional | - |  |
| `STRIPE_SECRET_KEY` | (empty) | optional | - |  |
| `STRIPE_WEBHOOK_SECRET` | (empty) | optional | - |  |
| `STRIPE_PUBLISHABLE_KEY` | (empty) | optional | - |  |
| `STRIPE_PRICE_STARTER_MONTHLY` | (empty) | optional | - |  |
| `STRIPE_PRICE_STARTER_YEARLY` | (empty) | optional | - |  |
| `STRIPE_PRICE_PRO_MONTHLY` | (empty) | optional | - |  |
| `STRIPE_PRICE_PRO_YEARLY` | (empty) | optional | - |  |
| `STRIPE_PRICE_ENTERPRISE_MONTHLY` | (empty) | optional | - |  |
| `STRIPE_PRICE_ENTERPRISE_YEARLY` | (empty) | optional | - |  |
<!-- settings-table-end -->

## 2. Process environment only

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | (empty = development on SQLite) | REQUIRED with Postgres: `production`, `prod`, `staging`, `demo`, `development`, `dev`, `ci` or `test`. `production` or `staging` turns production rules on even with SQLite; also labels telemetry and Sentry. The compose stack sets it for every backend container: `${APP_ENV:-production}`, so put `APP_ENV=staging` in `.env` on a staging box |
| `APP_CLOCK_START` | (unset) | **Test-only.** An ISO-8601 instant (`2026-11-25T10:00:00Z`) the API's clock starts at and runs from (`app/core/clock.py`): the browser journey runs on one simulated date (`frontend/e2e/support/start_backend.py`). Honoured only when `APP_ENV` is `test` or `ci`; ignored (WARN `clock_override_ignored`) under any other non-production `APP_ENV`; **FATAL `clock_override_in_production`** in production. Signed tokens are still stamped by the wall clock. The clock pins the instant; the business calendar (`BUSINESS_TIMEZONE`) is derived from it |
| `BUSINESS_TIMEZONE` | `Europe/Istanbul` | The customer's calendar (`app/core/clock.py`: `business_today()`, `business_month()`, `business_month_start_utc()`). "Today", "this month", the quota month, runway/radar/briefing dates and period labels are days in this IANA zone; a month starts at that zone's midnight on the 1st, not at UTC midnight. Türkiye has no DST (fixed UTC+3 since 2016), so a business day is always 24 hours; without a tz database the default falls back to a fixed +03:00. An unknown name is **FATAL `invalid_business_timezone`** at start (preflight) and raises wherever it is read, the quota count included: it can never read as "0 used" or as UTC. The browser's "today" (download names, the e-Fatura default range: `frontend/src/lib/businessDate.ts`) follows `NEXT_PUBLIC_BUSINESS_TIMEZONE` (default `Europe/Istanbul`; set it to the same value at build time when this one is changed). Storage stays UTC: timestamps, token expiry and retention ages are not affected |
| `TIKTOKEN_CACHE_DIR` | `/opt/tiktoken` in the image (the Dockerfile fetches the vocabulary there at build time) | Where the tokenizer vocabulary is read (`app/services/token_count.py`). Used only when a model call could happen (a real key and `LLM_DATA_MODE` other than `off`); the running container never downloads it. A missing file means the 4-characters-per-token estimate and one WARNING. `DATA_GYM_CACHE_DIR` is tiktoken's older name for the same directory; an empty value disables caching and is treated as "no file" |
| `DATA_GYM_CACHE_DIR` | (unset) | See `TIKTOKEN_CACHE_DIR` |
| `LOG_LEVEL` | `INFO` | `DEBUG` in production is a WARN finding |
| `LOG_FORMAT` | `json` | `json` or anything else for plain text. Both mask e-mail addresses, IBANs and credentials |
| `SENTRY_DSN` | (unset) | error tracking, **off unless set** (a third-party transfer: decide with the KVKK documents first). When on: no default PII, no request bodies, no cookies or credential headers, no local variables; e-mails, IBANs and bearer tokens in messages are masked before anything leaves (`services/sentry_monitoring.py`). Unset = errors only in the container log (WARN finding) |
| `SENTRY_ENVIRONMENT` | `APP_ENV`, else `production` | Sentry environment tag |
| `SENTRY_TRACES_SAMPLE_RATE` | `0.05` | performance tracing sample rate |
| `GIT_SHA` | (unset) | commit of the image; shown on `/api/v1/version`, used as the Sentry release |
| `IMAGE_TAG` | (unset) | the compose stack tags images with it and passes it as the `GIT_SHA` build arg and runtime value (the deploy sets it to the commit); `/api/v1/version` reports it |
| `BUILD_TIME` | (unset) | build timestamp shown on `/api/v1/version` |
| `NEXTAUTH_SECRET` | (unset) | frontend session secret; the backend only refuses a template value when a shared `.env` carries it |
| `USE_SQLITE` | `true` | also read directly by `app/core/redis_client.py` to switch Redis off for development |
| `REDIS_URL` | `redis://localhost:6379/0` | also read directly by `app/services/agent_bus.py` |
| `DISABLE_REDIS` | (unset) | `true` (any case, blanks ignored: the client and the preflight read it one way) runs with no broker (development, tests). Under `APP_ENV` production/staging it is **FATAL `redis_disabled_in_production`**: the LLM token budget and the rate limiter would count per worker process, so two workers double every limit |
| `AGENT_BUS_REDIS` | (unset) | agent bus backend switch (`app/services/agent_bus.py`) |
| `LANGGRAPH_CHECKPOINT` | follows `USE_SQLITE` | `memory`, `sqlite` or `postgres` checkpoint store. In production (not SQLite, or `APP_ENV` production/staging) a `postgres`/`sqlite` store that cannot be built stops the process; there is no fallback to memory. `/api/v1/ready` reports `checkpointer` |
| `OTEL_ENABLED`, `OTEL_ENDPOINT`, `OTEL_EXPORTER`, `JAEGER_HOST`, `JAEGER_PORT` | off | OpenTelemetry tracing (`app/services/telemetry.py`) |
| `LANGSMITH_ENABLED`, `LANGSMITH_EXTERNAL_TRACING_ACK`, `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT`, `LANGSMITH_PROJECT`, `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, `LANGCHAIN_ENDPOINT`, `LANGCHAIN_PROJECT` | off, locked | LangSmith tracing sends every prompt and response (company data, KVKK) to a third party: leave off with company data. At startup `app/services/telemetry.py` forces `LANGSMITH_TRACING`, `LANGSMITH_TRACING_V2`, `LANGCHAIN_TRACING_V2` and `LANGCHAIN_TRACING` to `false` whatever the environment says, so setting those directly does nothing. Tracing turns on only with `LANGSMITH_ENABLED=true`, `LANGSMITH_API_KEY` and `LANGSMITH_EXTERNAL_TRACING_ACK=prompts-and-company-data-leave-the-platform`; without the acknowledgement the app logs a refusal and stays off |
| `CSUITE_URL`, `CSUITE_API_KEY` | (unset) | the MCP server's client (`app/mcp/server.py`), not the API |

## 3. Frontend and compose (not read by the backend)

| Variable | Where | Purpose |
|---|---|---|
| `NEXTAUTH_URL`, `NEXTAUTH_SECRET` | frontend, runtime | NextAuth. Secret: `openssl rand -base64 32` |
| `NEXT_PUBLIC_API_URL` | frontend, **build time** | public API URL baked into the browser bundle |
| `NEXT_PUBLIC_DEMO_MODE` | frontend, **build time** | `false` in production |
| `NEXT_PUBLIC_LEGACY_DASHBOARDS` | frontend, **build time** | `false` (default): placeholder dashboards stay hidden |
| `NEXT_PUBLIC_BRAND_NAME`, `NEXT_PUBLIC_BRAND_DOMAIN`, `NEXT_PUBLIC_BRAND_APP_URL`, `NEXT_PUBLIC_BRAND_CONTACT_EMAIL`, `NEXT_PUBLIC_BRAND_TWITTER_URL`, `NEXT_PUBLIC_BRAND_LINKEDIN_URL` | frontend, **build time** | brand strings; a runtime value changes nothing |
| `BACKEND_INTERNAL_URL` | frontend, runtime | server-side calls to the API inside the compose network. Sign-in uses it: `docker-compose.prod.yml` sets `http://backend:8000`, so the backend sees the frontend container as its (trusted) proxy and reads the customer's address that the frontend forwards in `X-Forwarded-For`; unset, the sign-in call goes to `NEXT_PUBLIC_API_URL` and, behind Caddy, every customer shares one login bucket (5/min). Never set it to a URL reachable from the internet |
| `CSP_REPORT_ONLY` | frontend, **runtime** | unset/`false` (default): the Content-Security-Policy is enforced. `1`/`true`/`yes`/`on`: the same policy is sent as `Content-Security-Policy-Report-Only` (nothing is blocked; violations show in the browser console, nothing is reported to a server or third party). Roll-out: run report-only first, open the pages in a browser, fix what the console lists, then unset it. Read by `frontend/src/middleware.ts` on every request, so a container restart is enough. Both compose files pass it from `.env` to the frontend service (`CSP_REPORT_ONLY: ${CSP_REPORT_ONLY:-}`; empty enforces) and `scripts/check-prod-compose.sh` allows it |
| `BACKEND_PORT`, `FRONTEND_PORT`, `BACKEND_IMAGE`, `FRONTEND_IMAGE`, `GITHUB_REPOSITORY` | `docker-compose.yml` | ports and image names |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | compose and Settings | database name and the OWNER role's user and password (the compose file hands them to the postgres container and to `migrate`; the running services get the application role instead) |
| `POSTGRES_APP_USER`, `POSTGRES_APP_PASSWORD` | `docker-compose.prod.yml` (password required) | the DML-only role (default user `aicfo_app`) created by `deploy/postgres/10-app-role.sh`; the compose file sets it as the services' `POSTGRES_USER` / `POSTGRES_PASSWORD`. Existing volume: runbook §7 |
| `REDIS_PASSWORD` | `docker-compose.prod.yml` (required) | Redis `requirepass`; also a backend setting (section 1) that is added to the services' `REDIS_URL` |
| `APP_DOMAIN`, `API_DOMAIN`, `ACME_EMAIL` | staging stack (`docker-compose.prod.yml`, required) | public hostnames of the frontend and the API; the Let's Encrypt account e-mail. The compose file derives `BACKEND_CORS_ORIGINS`, `FRONTEND_URL`, `BRAND_APP_URL`, `BACKEND_URL` and the frontend's `NEXTAUTH_URL`/`NEXT_PUBLIC_API_URL` from them |
| `AGE_RECIPIENT`, `BACKUP_RCLONE_REMOTE` | `scripts/backup.sh` (required) | the `age1...` public key and the rclone `remote:path` of the off-server copy |
| `BACKUP_RETENTION_DAYS`, `BACKUP_KEEP_LOCAL`, `BACKUP_LOCAL_DIR` | `scripts/backup.sh` | remote retention (default 14 days), newest archives kept on the server (default 2), staging directory (default `/var/backups/aicfo`) |
| `COMPOSE_FILE` | `scripts/backup.sh` | compose file the script talks to (default `docker-compose.prod.yml`) |


**Browser security headers.** Owned by the frontend (Next.js): `Content-Security-Policy` (per-request nonce, `src/middleware.ts` and `src/lib/csp.ts`), `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `X-XSS-Protection: 0` (`next.config.mjs`). Owned by Caddy: `Strict-Transport-Security` and the `?` defaults of `X-Content-Type-Options`, `X-Frame-Options` and `Referrer-Policy`, which apply only when the app sent none. The policy allows the page's own origin and the one `NEXT_PUBLIC_API_URL` origin (http(s) and ws(s)) for `connect-src`; a new third-party origin (analytics, CDN, embedded frame) needs an edit to `src/lib/csp.ts`.

`NEXT_PUBLIC_*` values are inlined by `next build`: set them as build arguments, not on the running
container (the frontend `Dockerfile` takes `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_DEMO_MODE` and
`NEXT_PUBLIC_LEGACY_DASHBOARDS`; the compose stack passes the first two from `API_DOMAIN`/`false` and the
third from `.env`, default `false`).

**What each compose service sees.** The backend containers (`migrate`, `backend`, `worker`,
`worker-maintenance`) read the whole `.env` plus the fixed values the compose file sets (`APP_ENV`,
`USE_SQLITE=false`, `SCHEDULER_PROCESS=worker`, `TRUSTED_PROXY_COUNT=1`, `ALLOW_INLINE_JOB_FALLBACK=false`,
`GIT_SHA`, the Postgres/Redis hosts, the database user and password (the application role; only `migrate` gets the owner's), `REDIS_URL`, the public URLs): a value of those in `.env` is ignored. Postgres gets
only `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (owner) and `POSTGRES_APP_USER`, `POSTGRES_APP_PASSWORD` (for the init script). Redis gets `REDIS_PASSWORD`. Caddy gets `APP_DOMAIN`, `API_DOMAIN`, `ACME_EMAIL`.
The frontend gets exactly `NEXT_PUBLIC_API_URL`, `NEXTAUTH_URL`, `NEXTAUTH_SECRET` and `BACKEND_INTERNAL_URL` (fixed by the compose file) at runtime and no backend secret;
`scripts/check-prod-compose.sh` fails CI if that changes.

## 4. Read by nothing

Earlier `.env.example` files documented variables no code reads. They are gone from `.env.example`.
Setting them changes nothing:

| Variable | What it implied | Reality |
|---|---|---|
| `PILOT_REQUIRE_INVITE`, `PILOT_MODE`, `PILOT_MAX_USERS` | an invite requirement and a user cap | **Removed (PR #139).** They were read by nothing and registration was open. `REGISTRATION_MODE` replaces them and is enforced by `/auth/register`, SSO and `/org/create`; there is no user cap (the number of companies is the number of pilot invites an operator issues). The Kubernetes and Helm config maps no longer set them |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_BUCKET`, `AWS_S3_REGION` | S3 storage | `STORAGE_BACKEND` is read by nothing; files go to `STORAGE_LOCAL_PATH` |
| `DEFAULT_COUNTRY_CODE`, `DEFAULT_BASE_CURRENCY`, `DEFAULT_LOCALE` | organisation defaults | not read |
| `EMAIL_INGEST_API_KEY`, `EMAIL_ALLOWED_DOMAINS`, `EMAIL_MAX_ATTACHMENT_MB` | inbound mail guard | the inbound webhook uses `EMAIL_INBOUND_SECRET`; the others are not read |
| `PARASUT_REDIRECT_URI` | callback address | built from `BACKEND_URL` (the compose stack sets `BACKEND_URL` from `API_DOMAIN`); setting this variable changes nothing |
