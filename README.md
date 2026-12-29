# C-Suite

> **A management operating system for the growing family business.**
> Runs finance, accounting and reporting with a real approval structure and a
> full decision trail — so the company can outgrow its founder.

[![Tests](https://img.shields.io/badge/tests-3365%20passing-brightgreen)](backend/)
[![Stack](https://img.shields.io/badge/stack-Next.js%2014%20%2B%20FastAPI%20%2B%20LangGraph-blue)](.)
[![License](https://img.shields.io/badge/license-MIT-gray)](LICENSE)

---

## The problem

Most Turkish companies are family businesses. Roughly a third survive into the
second generation, and far fewer into the third — and what usually kills them is
**governance, not the market**: every decision routes through the founder, there
is no delegated authority, no audit-ready record of why anything was booked, and
no institutional memory when a key person leaves.

This is the *institutionalisation* ("kurumsallaşma") problem. Software cannot do
the human half of it — that is advisory, legal and family work. What software
**can** do is make the disciplined half automatic: a delegation policy that
decides and escalates, a defensible record of every entry, and a measurable
score for how far along you are.

The wedge in is the boring, painful, daily work: **CFO-grade financial analysis
plus deep Turkish accounting** (THP/SMMM, GİB e-Fatura, bank statement parsers)
for companies that cannot hire a CFO.

---

## The two halves

### 1. The executive lenses — what the data says

| Agent | Coverage | Data basis |
|-------|----------|------------|
| **CFO** | P&L, cash flow, forecast, budget variance, tax calendar, anomaly detection | **Your uploaded data** |
| **Accounting (TR)** | THP classification, double-entry journal, trial balance, SMMM review queue | **Your uploaded data** |
| **CEO** | Strategic priorities, SWOT, OKR, board deck synthesis | Aggregates the other agents |
| **Risk / Audit / Compliance** | KRI monitoring, cascade simulation, anomaly flagging, TR regulation catalog | Derived + rule-based |
| **CTO** | Tech debt, incidents, engineering velocity | **Connect GitHub** for real data, otherwise estimated |
| **CMO / CHRO / COO** | CAC/LTV, attrition, SLA, resource utilisation | Paste CSV for real data, otherwise estimated |

**About "estimated":** with no connected domain source, the CTO/CMO/CHRO/COO
kernels extrapolate from your CFO financials times fixed sector benchmarks. The
platform labels that everywhere it appears (`data_source: real | estimated |
benchmark`), badges it red in the UI, and **refuses to let a synthetic result
auto-trigger any downstream agent**. See `app/platform/provenance.py`.

### 2. The governance layer — why you can trust it

| Capability | What it does |
|---|---|
| **Yetki Matrisi** (delegation of authority) | Ordered policy rules — amount bands, confidence, related-party, fixed asset → auto-approve, require named approvers, or block. Versioned per org, edited by the owner. Replaces "ask the boss". |
| **Kurumsallaşma Endeksi** | 0–100 institutionalisation score across financial discipline, delegated authority, decision traceability, human oversight, process cadence and key-person risk — computed from real platform activity, tracked over time. |
| **İlişkili Taraf Sicili** | The register of parties the company is connected to — partners, directors, family, affiliates — matched against every counterparty. A match sets `is_related_party`, which the delegation matrix escalates to the owner with a disclosure requirement. The undisclosed ordinary transaction (rent to a family building, a service from a brother-in-law's company) is the classic family-business governance failure, and TMS 24 requires it disclosed. |
| **e-Defter (GİB)** | The monthly journal XML is generated from the same stored entries the SMMM approved and the packet sealed, so the legal filing cannot diverge from the audited record. |
| **SMMM Savunulabilirlik Paketi** | One hash-sealed record per period: every journal entry with its basis, AI confidence, and whether a human approved/corrected it or the AI posted it automatically. Built for a tax inspection. |
| **Confidence gate + decomposition** | Runs below the confidence threshold hold for a human — and the UI shows *which step* dragged the score down, not just that it did. |
| **Independent reconciliation** | A separate graph step re-checks the arithmetic identities and flags narrative figures unsupported by computed values. Nothing grades its own homework. |
| **Durable run ledger** | Every pipeline run is recorded, resumable, and reported on (`/runs/slo` — success rate, p50/p95 latency, cost). |

See [INTERNATIONAL_PLATFORM.md](INTERNATIONAL_PLATFORM.md) for the locale /
regional-pack contracts — the Turkish pack is the deepest, but the data plane is
locale-agnostic.

## Quick Start

Runs on one machine with SQLite: no Docker, no Postgres, no Redis, no LLM key. The commands are bash (on
Windows: Git Bash). Last walked end to end on Windows 11 with Python 3.12 and Node 24.

### Prerequisites

- Python 3.11+
- Node.js 18+
- Docker only for the [Docker demo](#one-command-demo-docker) below

### 1. Clone

```bash
git clone https://github.com/Enesp4rl4k/agentic-cfo.git
cd agentic-cfo
```

No `.env` file is needed for this path: the defaults are the local ones. (The `.env` in the repository root is
for `docker-compose.yml`; see [Environment Variables](#environment-variables).)

### 2. Backend (:8000)

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate        # Windows (Git Bash); Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
uvicorn app.main:app --port 8000
```

SQLite is the default (`USE_SQLITE=true`): the API creates its tables at startup, in `backend/aicfo_dev.db`.
**Do not run `alembic upgrade head` here.** The migrations are for PostgreSQL; on SQLite the command stops at
migration 005 with `NotImplementedError` and leaves a half-built `aicfo_dev.db` behind (if that happened, stop
the API, delete the file and start again).

The startup log prints a list of `preflight` warnings (template secret, no mail sender, no LLM key). They are
expected on a laptop. Check: `curl http://localhost:8000/health` answers `{"status":"ok"}`.

### 3. First account and sample company

Sign-up is by invitation only by default (`REGISTRATION_MODE=invite_only`): the Register page says so and
`POST /api/v1/auth/register` answers 403. On your own machine, create the first owner account together with a
fictional sample company from a second terminal, while the API is running:

```bash
cd backend
source .venv/Scripts/activate
export DEMO_SAHIP_PAROLA='<a password of at least 12 characters>'   # read once, never printed
python scripts/seed_demo_org.py --sahip sahip@ornek-ticaret.com
```

It creates "Örnek Ticaret A.Ş." (tr-TR, TRY; every name and number is made up) with two bank statements, eight
open invoices and three cheques/notes, all through the real upload and calculation path. Running it again adds
nothing twice. Details: [README.demo.md](README.demo.md).

To start from an empty company of your own through the Register page instead, start the API with
`REGISTRATION_MODE=open EMAIL_VERIFICATION_REQUIRED=false`. Both are for a local machine only. No mail is sent
locally, so with verification left on the new account is created but can never sign in.

### 4. Frontend (:3000)

```bash
cd frontend
npm install
export NEXT_PUBLIC_API_URL=http://localhost:8000
export NEXTAUTH_URL=http://localhost:3000
export NEXTAUTH_SECRET='<any long random text>'
npm run dev
```

`npm run dev` does not read the repository root `.env`. Without `NEXTAUTH_SECRET` every sign-in comes back to
the login page with `error=Configuration`.

### 5. Open

- **Login:** http://localhost:3000/auth/login, with the `--sahip` address and the password from step 3. It
  opens `/bu-hafta`; the sample company also fills `/baglan`, `/nakit-radari`, `/cek-senet`, `/takvim` and
  `/kararlar`.
- **API docs:** http://localhost:8000/docs (development only; production and the demo stack do not serve it)

### 6. Optional: the Logo Tiger sample through the upload API

```bash
# from the repository root, with the backend's virtual environment active and DEMO_SAHIP_PAROLA still set
pip install rich
python demo/seed.py --email sahip@ornek-ticaret.com
```

Signs in as that user, uploads `demo/data/logo_tiger_2024.csv` (163 rows), waits for the analysis and prints a
P&L summary with a link to `/pnl?job=<id>`. It needs no LLM key: with `LLM_DATA_MODE=off` (the default) the
figures are computed without a model call.

The sample company is on the free plan, which allows 3 uploads a month. Step 3 uses two of them and this
script the third, so the API refuses a further upload with 402 until the next month. To start over: stop the API, delete `backend/aicfo_dev.db` and `backend/uploads/`, and repeat
from step 2.

---

## One-command demo (Docker)

```bash
docker compose -f docker-compose.demo.yml up
```

Brings up Postgres, Redis, the API, the worker and the frontend. Configuration is
read from `.env.demo.example` directly — no copy step needed. Then open
http://localhost:3000.

---

## Architecture

```
┌─────────────────────────────────────────────────┐
│                 Next.js 14 Frontend              │
│  Landing · Auth · Dashboard · Chat · Settings   │
└──────────────────┬──────────────────────────────┘
                   │ REST + SSE
┌──────────────────▼──────────────────────────────┐
│                FastAPI Backend                  │
│                                                 │
│  ┌──────────────────────────────────────────┐   │
│  │   CFO pipeline (LangGraph, checkpointed) │   │
│  │   ingest → pnl → cashflow → forecast →   │   │
│  │   anomaly → tax → budget → alert →       │   │
│  │   reconcile → verifier → report          │   │
│  └───────────────┬──────────────────────────┘   │
│                  │ approval gate (human)        │
│  ┌───────────────▼──────────────────────────┐   │
│  │   TR accounting → board deck  (L3 auto)  │   │
│  └──────────────────────────────────────────┘   │
│                                                 │
│  Other roles (CEO/Risk/CTO/…) are separate      │
│  graphs, composed by the conductor.             │
│                                                 │
│  Model Gateway — the single LLM egress point:   │
│  routing · retry · cost ledger · org budget     │
│                                                 │
│  Connector Platform — ports & adapters for      │
│  external sources → canonical tables            │
│                                                 │
│  PostgreSQL · Redis · Alembic migrations        │
└─────────────────────────────────────────────────┘
```

---

## Features

### Financial Intelligence
- **P&L Statement** — revenue, COGS, OPEX breakdown, waterfall chart
- **Cash Flow** — operating/investing/financing with running balance table
- **12-Month Forecast** — Monte Carlo fan chart, 3 scenarios, monthly breakdown
- **Budget Variance** — planned vs actual with alert thresholds
- **Tax Calendar** — VAT, withholding, corporate tax payment schedule

### Governance & trust
- **Delegation of authority** — versioned per-org policy decides auto-approve vs named approvers vs block
- **Institutionalisation index** — 0–100 across six dimensions, tracked over time
- **Defensibility packet** — hash-sealed, per-period audit-defence record for the SMMM
- **Provenance labelling** — every metric carries `real | estimated | benchmark`; synthetic results cannot auto-trigger downstream agents
- **Confidence gate + decomposition** — low-confidence runs hold for a human, and the weakest step is named
- **Independent reconciliation** — a separate step re-checks arithmetic and flags ungrounded narrative figures
- **Durable runs** — resumable pipelines, run ledger, `/runs/slo` latency + cost reporting

### AI & Agents
- **Specialised agents** across finance, accounting and the C-suite lenses
- **Model Gateway** — one LLM egress point with routing, retry, per-org budget and a cost ledger
- **Real-time SSE streaming** — watch each agent step live
- **Natural language queries** — ask anything about your finances
- **Structured LLM output** — Pydantic schemas, template fallbacks for dev mode
- **Anomaly detection** — duplicate payments, unusual amounts, vendor concentration

### Platform
- **Multi-tenant workspaces** — invite team members, role-based access (owner/admin/cfo/smmm/analyst/viewer; one owner per company, who invites everyone else)
- **NextAuth.js authentication** — JWT, refresh tokens, API key support
- **OCR pipeline** — PyMuPDF + pdfplumber + Tesseract for PDF invoices
- **Turkish accounting parsers** — Logo Tiger, Paraşüt, GİB e-Fatura, Akbank, Garanti, İş Bankası
- **OpenTelemetry** — structured JSON logs, LangSmith traces
- **Audit trail** — every action logged with user + org context

### UI/UX
- **Command Center** — all agents, cross-domain risks, quick wins
- **Transactions** — sortable columns, pagination, CSV export
- **Anomalies** — grouped by severity, collapsible sections, confidence bars
- **Risk dashboard** — KRI gauge cards, heatmap, risk matrix scatter plot
- **Chat** — markdown rendering, follow-up chips, typing indicator

---

## Environment Variables

```env
# LLM
OPENAI_API_KEY=your-llm-api-key-here
LLM_MODEL=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com

# Database (SQLite for dev, PostgreSQL for prod)
USE_SQLITE=true

# Auth
NEXTAUTH_SECRET=your-32-char-secret
NEXTAUTH_URL=http://localhost:3000
NEXT_PUBLIC_API_URL=http://localhost:8000
```

See `.env.example` for all options.

Where a value is read from depends on how the process is started. `docker-compose.yml` reads the `.env` in the
repository root. An API started from `backend/` (the Quick Start) reads its own environment and
`backend/.env`, not the root file. `npm run dev` in `frontend/` reads its own environment: export the three
`NEXT*` values there, as in Quick Start step 4.

---

## Testing

```bash
cd backend
pytest tests/ -q          # run all 3365 tests
pytest tests/ -m eval     # golden-case evaluation gate only
pytest tests/ -x          # stop on first failure
```

No test makes a live LLM call — the Model Gateway short-circuits on a placeholder
key and agents fall back to deterministic templates. Tests that need persistence
use an in-memory SQLite database.

Full gate — unit tests, lint, the strict-typing allowlist, structural checks and
the golden-case eval:

```bash
./scripts/proof.sh --fast          # 34 checks; 38 with BACKEND_URL set
python scripts/verify.py --backend # backend only (Windows-friendly)
```

### Live checks against a running instance

`proof.sh` has live checks that are **skipped unless `BACKEND_URL` is set** — and
skipped checks hide real bugs. You do not need a deployment to run them: the API
boots standalone on SQLite with no Postgres, Redis or Docker.

```bash
cd backend
USE_SQLITE=true BACKEND_SECRET_KEY=<32+ chars> OPENAI_API_KEY=llm-placeholder   uvicorn app.main:app --port 8000

# in another shell, from the repo root
BACKEND_URL=http://127.0.0.1:8000 ./scripts/staging-smoke.sh
BACKEND_URL=http://127.0.0.1:8000 ./scripts/proof.sh --fast   # 38 checks
```

The **worker path** (upload → queued analysis) needs no broker either. If Redis
is unreachable, `enqueue_analysis` runs the pipeline inline in the API process
instead of dropping the job — loudly, and only for connection errors:

```
WARNING app.worker  Broker unreachable (...) — running CFO analysis inline for
job=... No durability: this run will not survive a restart and is not retried.
```

That is a laptop convenience, not a production mode: an inline run dies with the
process and is never retried. Set `ALLOW_INLINE_JOB_FALLBACK=false` in any
deployment that has a worker, so a broker outage fails loudly instead of quietly
degrading. The full path end to end:

```bash
BACKEND_URL=http://127.0.0.1:8000 GOLDEN_EMAIL=you@example.com   GOLDEN_PASSWORD=... ./scripts/golden-path-e2e.sh
```

### The governance chain, end to end

`scripts/tr-governance-e2e.sh` runs the institutionalisation story against a live
instance and needs nothing but the API:

```bash
BACKEND_URL=http://127.0.0.1:8000 ./scripts/tr-governance-e2e.sh
```

register → create workspace → enable the TR pack → upload → CFO analysis → THP
double-entry journal → SMMM approves every entry → hash-sealed defensibility
packet (+ PDF) → delegation-of-authority policy → institutionalisation index.

The last assertion is the one that matters: the index is computed from real
platform activity, so it can only rise if every step above actually did
something. On the sample fixture it goes **26 (E) → 61 (C)**. `proof.sh` runs
this whenever `BACKEND_URL` is set.

### Route liveness sweep

```bash
BACKEND_URL=http://127.0.0.1:8000 python scripts/route_sweep.py
```

Takes the route list from the repo's own `app.openapi()` (production hides `/openapi.json`), calls every registered route once, and reports only the
500s — a 401/404/422 means the route is alive and rejecting input properly. It
registers a user, creates a workspace and enables the TR pack first, because the
gated routes are the ones most worth probing. Destructive and outbound routes
(DELETE, webhooks, anything that sends mail or money) are skipped by name, each
with its reason in `SKIP`.

If the instance does serve `/openapi.json` (development, not production) and its routes differ from the checkout's, the sweep
fails and names up to 20 of the differing routes: it would be probing a different commit than the one you think you are
testing. An instance that answers 404 for `/openapi.json` is skipped, not failed. `--allow-route-mismatch` turns the
failure into a warning.

This is the check that finds handlers nobody has ever called. Its first run over
309 routes turned up ten, including a board deck that had always come back blank
and a workspace endpoint no user could call twice.

### Page render sweep

```bash
FRONTEND_URL=http://localhost:3000 BACKEND_URL=http://localhost:8000   python scripts/page_sweep.py
```

The same probe for the frontend. It registers a user, creates a workspace,
enables the TR pack, logs in through the real form, then visits every page found
under `frontend/src/app` and fails on any of four things: a rendered error
boundary, an uncaught exception, a page that rendered almost nothing, or a page
that calls one endpoint more than a dozen times.

That last check is not cosmetic. The first run found two dead pages — one
reading `{data: {jobs}}` as an array, one dereferencing through an optional
chain that stopped a level too early — and, underneath them, every page firing
`/org/me` eight or nine times because `useOrgSettings` kept its own state
instead of sharing a query. Over a full sweep that was 3,540 calls and 3,212
rate-limited responses; it is 42 calls and 3 now.

`proof.sh` runs it whenever `FRONTEND_URL` is set. Playwright drives an already
installed Chrome or Edge in preference to its own bundled Chromium, which needs
an MSVC runtime that a stock Windows box does not have.

### The chain, clicked

```bash
FRONTEND_URL=http://localhost:3000 BACKEND_URL=http://localhost:8000   python scripts/flow_e2e.py
```

`tr-governance-e2e.sh` proves the governance chain over the API. This proves it
is reachable by clicking: the file picker on `/upload`, the autopilot button on
`/tr-vertical`, the approve control on `/smmm-onay`, then the packet and the
index. Rendering is not the same as working, and the API path is not the path a
user takes — its first run found that uploading through the interface created a
job that never ran, and that the autopilot silently dropped every entry the
authority matrix had reserved for a human.

It does not retry and has no tolerance band. Every `database is locked` the
sweep produced turned out to be a single missing commit in the semantic rebuild
that held a write transaction open for the life of the process — after one
rebuild the instance accepted no further writes at all. Smoothing that over as
"probably contention" is exactly how it stayed hidden.

If a previously-created `backend/aicfo_dev.db` predates a migration, endpoints
will 500 with `no such column` — `create_all` never alters existing tables.
Delete the file and let it rebuild.

---

## Roadmap

**Now — getting it in front of real users**
- [ ] Deploy a live environment (the live checks in `proof.sh` are skipped without one)
- [ ] One polished end-to-end demo path: upload → analysis → journal → approval → sealed packet → index moves
- [ ] Process a real company's bank statement and e-Fatura

**Next — governance depth**
- [ ] Governance calendar — monthly board pack with action-item tracking
- [ ] Related-party (ilişkili taraf) register — detect, disclose, monitor
- [ ] Owner vs operator dashboard split
- [ ] Decision provenance graph — click any board-deck figure down to its source row

**Later**
- [ ] Second connector (accounting/payroll) to take another C-level off estimated data
- [ ] Eval corpora for every L2+ agent, with per-agent calibration in CI
- [ ] Stripe billing, SSO/SAML, Slack alerts

---

## Naming and identity

The product is **C-Suite** — the umbrella term for the CEO/CFO/CTO/CMO/CHRO/COO
roles the agents actually play.

The name, domain and contact addresses live in configuration, not in the code:
`backend/app/core/branding.py` and `frontend/src/lib/branding.ts` resolve every
user-visible mention from `BRAND_*` / `NEXT_PUBLIC_BRAND_*`. Renaming is an env
change.

Two things are deliberately still open. There is **no domain yet**, so
`BRAND_DOMAIN` is empty (see below for what that does). And "C-Suite" is an
ordinary industry term, which makes it clear to a buyer but very hard to
register as a trademark — if exclusivity matters later, the mark would need to
be a distinctive compound rather than the bare phrase.

`BRAND_DOMAIN` is empty by default and that is deliberate. With no domain set,
contact addresses resolve to nothing and the app says so — the KVKK/GDPR
processing-activity record returns `contact_configured: false` rather than
naming a mailbox nobody owns.

## License

MIT — see [LICENSE](LICENSE). Copyright is held under the product name; if
C-Suite is later incorporated, update the notice to the registered entity so
there is a legal person able to enforce it.
