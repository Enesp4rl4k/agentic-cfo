# Dependency audit (pip-audit, npm audit)

Readiness row 8.10. **This is a manual script, not an automated check.** `.github/` is frozen (owner rule), so there is no scheduled workflow and no Dependabot. Nothing runs the audit unless a person does. (Pull requests are separately scanned by the blocking Trivy job described in `docs/ops/dependency-pinning.md`; this script adds the npm side, a second advisory source and the accepted-risk list.)

## Run it

    sh scripts/dep-audit.sh

- **When:** before every release, and once a month (put it in the monthly operations round).
- **Needs:** python 3.8+, npm, network (PyPI, api.osv.dev, the npm registry).
- **Backend:** `pip-audit` over `backend/constraints.txt`, the full pinned set that `backend/Dockerfile` installs (`requirements.txt` is a subset, enforced by `backend/tests/test_dependency_pins.py`). pip-audit lives in a throwaway venv, `.dep-audit-venv/` (git-ignored, created on the first run); it is never added to `requirements.txt` and nothing is installed system-wide.
- **Frontend:** `npm audit --omit=dev` in `frontend/` (gating), then a full `npm audit` including devDependencies (information only, never fails the run).
- **Settings:** `DEP_AUDIT_FAIL_ON=low|moderate|high|critical` (default `high`), `DEP_AUDIT_ACCEPTED` (accepted-risk file), `DEP_AUDIT_VENV`, `DEP_AUDIT_PIP_AUDIT` (pip-audit version), `DEP_AUDIT_SKIP="backend frontend"`.

## Read the output

Each section lists one row per advisory: package, installed version, advisory id, severity, fixed-in. Severity comes from the GitHub advisory record via OSV (pip-audit itself does not rate; `unknown` means no source rates it, and unknown counts as blocking). For npm, `fixed in` is `package@version (MAJOR)` when the fix needs a major bump, `available` when `npm audit fix` can do it.

Exit code: `0` nothing at or above the threshold that is not accepted; `1` at least one such finding (the `BLOCKING` line says how many); `2` the audit could not run (no network, no npm, venv failed). A finding fails only if it is at or above the threshold **and** not in `scripts/dep-audit-accepted.txt` with an unexpired date.

What to do with a finding:
1. Fix is a patch or minor bump: bump it (`backend/requirements.txt` and `constraints.txt` together, procedure in `dependency-pinning.md`; frontend `npm audit fix`), run the tests, ship.
2. Fix needs a major bump or breaks tests: do not force it. Decide whether the vulnerable code path is reachable (read the advisory, grep the code), then either schedule the migration or add an accepted-risk line (`ID  expiry-date  reason`) and a row below. Expiry is 90 days at most; an expired line blocks again, which is the reminder.
3. No fix exists: same as 2.

## Accepted-risk list (2026-12-12, updated after the Next 15 move)

Machine-readable copy: `scripts/dep-audit-accepted.txt`. Last full run 2026-12-12 before the Next move: backend 7 findings, frontend production 31, frontend full 54. After the Next 15.5.29 / React 19 move (same day, `sh scripts/dep-audit.sh`): backend 7 (unchanged), frontend production **0** (was 31), frontend full 19 (was 54; all vitest/vite/esbuild/glob/minimatch dev tooling); none unaccepted at `high`.

| Package (version) | Advisory | Severity | Why accepted | Until |
|---|---|---|---|---|
| python-jose 3.5.0 | PYSEC-2026-4298 / CVE-2026-85394 / GHSA-3qf3-8w2g-rqmx | critical | No fixed release. Not reachable today: only `jwt.decode(..., algorithms=["HS256"])` with a symmetric secret (`app/services/auth.py`). Replacing python-jose is a follow-up. | 2027-03-12 |
| ecdsa 0.19.2 | PYSEC-2026-1325 / CVE-2024-23342 | high | No fixed release. Pulled in by python-jose only; nothing signs with ECDSA. | 2027-03-12 |
| orjson 3.13.0 | PYSEC-2026-4403, -4404, -4405, -4406 (GHSA-8w9h-qcf8-jg86, GHSA-gxwc-9pfr-x84p, GHSA-xx49-6mph-j9xm, GHSA-x24x-6cph-g679) | not rated | 3.13.0 is the newest release and is affected; no fix. Transitive (langsmith/langgraph); the app imports no `orjson`. Whether the libraries pass attacker-chosen data through it: unknown (bilinmiyor). Re-check on each orjson release. | 2027-03-12 |
| langchain-openai 1.1.9 | PYSEC-2026-76 / GHSA-r7w7-9xr2-qq2r | low | Below the threshold, so it does not need an accepted line. Fixed in 1.1.14, which needs openai 2.x (see `dependency-pinning.md`). | n/a |
| vite 5.4.21, vitest 2.1.9, @vitest/*, tinypool, glob, minimatch, esbuild 0.21.5 | 30+ advisories (full audit only, incl. 3 critical in vitest/tinypool) | critical | Dev-time test tooling, not in any image, only listed by the information-only section. Fix needs vitest 5 / vite 8 (major). | not gated |

Fixed on 2026-12-12 by the Next major move (`next` 14.2.35 to 15.5.29, `react`/`react-dom` 18.3.1 to 19; PR "Frontend: Next 15 / React 19"): all 28 `next` advisories (3 critical: GHSA-2464-fhr4-w9xw, GHSA-2xp9-vwfh-vxw4, GHSA-p293-qw3h-jr36; 8 high) and the 4 `postcss` advisories (GHSA-6g55-p6wh-862q, GHSA-r28c-9q8g-f849, GHSA-fxqj-rqcc-2cmp, GHSA-qx2v-qp2m-jg93). Next 15.5.29 is the last 15.x release and has no open advisory; 16.x was not needed. Next 15 still pins `postcss` 8.4.31 inside itself, so `package.json` carries `overrides: { next: { postcss: "^8.5.35" } }` and `postcss` ^8.5.35 as a devDependency: remove the override when a Next release ships a fixed postcss. `images.unoptimized` stays in `next.config.mjs` as defence in depth.

Also fixed: `@playwright/test` 1.52.0 to 1.65.1 (GHSA-7mvr-c777-76hp, high), done together with the first e2e run on the new stack (27 of 27 journey steps pass in Chromium).

Fixed earlier on 2026-12-12 (no major bump, tests pass): follow-redirects 1.16.0 to 1.16.3 (3 high), ws 8.21.2 to 8.23.2 and 7.5.13 to 7.5.15 (1 high), cross-spawn 7.0.6 to 7.1.2 (2 critical, 1 high; dev tree), postcss-selector-parser 6.1.4 to 6.1.6 (moderate), via `npm audit fix` (lockfile only; `package.json` unchanged).

## Ready-to-paste workflow (NOT INSTALLED)

`.github/` is frozen, so this file is **not** in the repository's workflows. The owner can add it later as `.github/workflows/dependency-audit.yml`; until then, run the script by hand.

```yaml
# NOT INSTALLED: pasted here for the owner. Do not assume it runs.
name: Dependency audit
on:
  schedule:
    - cron: "0 6 1 * *"   # monthly
  workflow_dispatch: {}
permissions:
  contents: read
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - run: sh scripts/dep-audit.sh
```
