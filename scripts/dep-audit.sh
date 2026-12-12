#!/bin/sh
# Dependency audit: known vulnerabilities in what the production images install.
#
#   backend   pip-audit over backend/constraints.txt (every pinned package, direct
#             and transitive; requirements.txt is a subset of it, see
#             backend/tests/test_dependency_pins.py)
#   frontend  `npm audit --omit=dev` over frontend/package-lock.json (gating),
#             then a full `npm audit` incl. devDependencies (information only)
#
# Manual, not scheduled: .github/ is frozen, so nothing runs this by itself.
# Run it before each release and once a month (docs/ops/dependency-audit.md).
#
# Exit code: 0 clean, 1 at least one finding at or above the threshold that is
# not accepted, 2 the audit itself could not run (no network, no python/npm).
#
# Environment (all optional):
#   DEP_AUDIT_FAIL_ON      low | moderate | high | critical   default high
#   DEP_AUDIT_ACCEPTED     accepted-risk file                 default scripts/dep-audit-accepted.txt
#   DEP_AUDIT_VENV         throwaway venv holding pip-audit   default .dep-audit-venv (git-ignored)
#   DEP_AUDIT_PIP_AUDIT    pip-audit version to install       default 2.10.1
#   DEP_AUDIT_SKIP         "backend", "frontend" or both separated by a space
#
# pip-audit is installed only into that venv, never into the app's
# requirements and never system-wide. Needs the network (PyPI, OSV, npm registry).
set -eu
cd "$(dirname "$0")/.."

FAIL_ON="${DEP_AUDIT_FAIL_ON:-high}"
ACCEPTED="${DEP_AUDIT_ACCEPTED:-scripts/dep-audit-accepted.txt}"
VENV="${DEP_AUDIT_VENV:-.dep-audit-venv}"
PIP_AUDIT_VERSION="${DEP_AUDIT_PIP_AUDIT:-2.10.1}"
SKIP="${DEP_AUDIT_SKIP:-}"

case "$FAIL_ON" in
  low|moderate|high|critical) ;;
  *) echo "dep-audit: DEP_AUDIT_FAIL_ON must be low, moderate, high or critical (got '$FAIL_ON')" >&2; exit 2 ;;
esac

PY=""
for candidate in python3 python; do
  if "$candidate" -c 'import sys' >/dev/null 2>&1; then PY="$candidate"; break; fi
done
[ -n "$PY" ] || { echo "dep-audit: python is required" >&2; exit 2; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT INT TERM
REPORT="$WORK/report.py"
STATUS=0

# One small program parses both tools' JSON, looks severities up and prints the
# summary. Exit 1 = gating findings, 0 = none.
cat > "$REPORT" <<'PYEOF'
import datetime, json, os, sys, urllib.request

ORDER = {"unknown": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}
mode, data_file, fail_on, accepted_file = sys.argv[1:5]
gating = mode in ("pip", "npm-prod")
today = datetime.date.today()


def accepted():
    out = {}
    if not os.path.exists(accepted_file):
        return out
    for raw in open(accepted_file, encoding="utf-8"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 2)  # ID EXPIRY reason
        if len(parts) < 2:
            continue
        try:
            expiry = datetime.date.fromisoformat(parts[1])
        except ValueError:
            continue
        out[parts[0].lower()] = (expiry, parts[2] if len(parts) > 2 else "")
    return out


ACCEPTED = accepted()
_cache = {}


def osv(vuln_id):
    if vuln_id not in _cache:
        try:
            url = "https://api.osv.dev/v1/vulns/" + vuln_id
            with urllib.request.urlopen(url, timeout=20) as resp:
                _cache[vuln_id] = json.load(resp)
        except Exception:
            _cache[vuln_id] = {}
    return _cache[vuln_id]


def osv_severity(ids):
    """GHSA records carry a plain LOW/MODERATE/HIGH/CRITICAL; PYSEC records point at them via aliases."""
    queue, seen = list(ids), set()
    while queue:
        vid = queue.pop(0)
        if vid in seen:
            continue
        seen.add(vid)
        rec = osv(vid)
        sev = str((rec.get("database_specific") or {}).get("severity", "")).lower()
        if sev in ORDER:
            return sev
        queue.extend(rec.get("aliases") or [])
    return "unknown"


rows = []  # package, version, id, severity, fixed, aliases
if mode == "pip":
    for dep in json.load(open(data_file, encoding="utf-8"))["dependencies"]:
        seen = set()
        for v in dep.get("vulns", []):
            if v["id"] in seen:
                continue
            seen.add(v["id"])
            ids = [v["id"]] + list(v.get("aliases", []))
            rows.append((dep["name"], dep["version"], v["id"], osv_severity(ids),
                         ", ".join(v.get("fix_versions") or []) or "none", ids))
else:
    report = json.load(open(data_file, encoding="utf-8"))
    if report.get("error"):
        sys.exit("dep-audit: npm audit failed: " + str(report["error"].get("summary", report["error"])))
    lock = json.load(open("frontend/package-lock.json", encoding="utf-8")).get("packages", {})
    for name, vuln in sorted((report.get("vulnerabilities") or {}).items()):
        fix = vuln.get("fixAvailable")
        if isinstance(fix, dict):
            fixed = "%s@%s%s" % (fix["name"], fix["version"], " (MAJOR)" if fix.get("isSemVerMajor") else "")
        else:
            fixed = "available" if fix else "none"
        installed = ", ".join(sorted({(lock.get(n) or {}).get("version", "?") for n in vuln.get("nodes", [])})) or "?"
        for via in vuln.get("via", []):
            if isinstance(via, dict) and via.get("url"):
                adv = via["url"].rstrip("/").rsplit("/", 1)[-1]
                rows.append((via.get("name", name), installed, adv, via.get("severity", "unknown"), fixed, [adv]))

blocking = []
print("  %-26s %-12s %-24s %-9s %s" % ("package", "installed", "advisory", "severity", "fixed in"))
for pkg, ver, adv, sev, fixed, ids in sorted(rows, key=lambda r: (-ORDER.get(r[3], 0), r[0], r[2])):
    note = ""
    hit = next((ACCEPTED[i.lower()] for i in ids + [pkg] if i.lower() in ACCEPTED), None)
    if hit and hit[0] >= today:
        note = "  [accepted until %s]" % hit[0]
    elif hit:
        note = "  [acceptance EXPIRED %s]" % hit[0]
    print("  %-26s %-12s %-24s %-9s %s%s" % (pkg, ver, adv, sev, fixed, note))
    if note.startswith("  [accepted"):
        continue
    # "unknown" severity cannot be shown to be below the bar, so it counts.
    if sev == "unknown" or ORDER.get(sev, 0) >= ORDER[fail_on]:
        blocking.append(adv)

counts = {}
for r in rows:
    counts[r[3]] = counts.get(r[3], 0) + 1
summary = ", ".join("%d %s" % (counts[k], k) for k in sorted(counts, key=lambda k: -ORDER.get(k, 0))) or "none"
print("  total: %d (%s)" % (len(rows), summary))
if gating and blocking:
    print("  BLOCKING (>= %s, not accepted): %d" % (fail_on, len(blocking)))
    sys.exit(1)
if gating:
    print("  no unaccepted finding at or above '%s'" % fail_on)
PYEOF

case " $SKIP " in
  *" backend "*) echo "== backend: skipped ==" ;;
  *)
    echo "== backend: pip-audit (backend/constraints.txt) =="
    VPY="$VENV/bin/python"
    [ -x "$VPY" ] || VPY="$VENV/Scripts/python.exe"
    if [ ! -x "$VPY" ]; then
      "$PY" -m venv "$VENV" || { echo "dep-audit: cannot create venv $VENV" >&2; exit 2; }
      VPY="$VENV/bin/python"; [ -x "$VPY" ] || VPY="$VENV/Scripts/python.exe"
    fi
    if ! "$VPY" -m pip_audit --version >/dev/null 2>&1; then
      "$VPY" -m pip install -q "pip-audit==$PIP_AUDIT_VERSION" || { echo "dep-audit: cannot install pip-audit into $VENV" >&2; exit 2; }
    fi
    # --no-deps/--disable-pip: the file already lists every package, pip resolves nothing.
    if "$VPY" -m pip_audit -r backend/constraints.txt --no-deps --disable-pip -f json -o "$WORK/pip.json" >/dev/null 2>"$WORK/pip.err" || [ -s "$WORK/pip.json" ]; then
      "$PY" "$REPORT" pip "$WORK/pip.json" "$FAIL_ON" "$ACCEPTED" || STATUS=1
    else
      cat "$WORK/pip.err" >&2; echo "dep-audit: pip-audit failed" >&2; exit 2
    fi
    ;;
esac

case " $SKIP " in
  *" frontend "*) echo "== frontend: skipped ==" ;;
  *)
    command -v npm >/dev/null 2>&1 || { echo "dep-audit: npm is required" >&2; exit 2; }
    echo "== frontend: npm audit --omit=dev (gating) =="
    # npm audit exits 1 when it finds something; the JSON is what counts.
    (cd frontend && npm audit --omit=dev --json > "$WORK/npm-prod.json" 2>"$WORK/npm.err") || true
    [ -s "$WORK/npm-prod.json" ] || { cat "$WORK/npm.err" >&2; echo "dep-audit: npm audit produced no output" >&2; exit 2; }
    "$PY" "$REPORT" npm-prod "$WORK/npm-prod.json" "$FAIL_ON" "$ACCEPTED" || STATUS=1
    echo "== frontend: npm audit, full incl. devDependencies (information only, never fails) =="
    (cd frontend && npm audit --json > "$WORK/npm-full.json" 2>>"$WORK/npm.err") || true
    if [ -s "$WORK/npm-full.json" ]; then
      "$PY" "$REPORT" npm-full "$WORK/npm-full.json" "$FAIL_ON" "$ACCEPTED" || true
    else
      echo "  (no output)"
    fi
    ;;
esac

echo "== result =="
if [ "$STATUS" -eq 0 ]; then echo "dep-audit: OK (threshold: $FAIL_ON)"; else echo "dep-audit: FAIL (threshold: $FAIL_ON)"; fi
exit "$STATUS"
