#!/usr/bin/env bash
# Restore drill: prove a backup made by scripts/backup.sh actually restores.
#
#   ./scripts/restore-drill.sh                      # newest archive on the remote
#   ./scripts/restore-drill.sh path/to/aicfo-….tar.age
#
# What it does, all in throwaway containers on a throwaway network (nothing
# published, nothing touching the live stack's volumes):
#   1. fetch + checksum-verify + decrypt the archive (needs the age PRIVATE key)
#   2. start an EMPTY pgvector/pgvector:pg16 and pg_restore the dump into it
#      The dump carries the table grants of the DML-only application role (POSTGRES_APP_USER), not the role itself
#      (roles live outside a database dump): the drill creates the role first, as a fresh cluster's init script does
#      (deploy/postgres/10-app-role.sh), and step 2b checks the restore brought the grants back
#   3. `alembic current` (with the backend image) must equal the revision
#      recorded at backup time, and be a head of the image's migrations
#   4. per-table row counts vs the backup's manifest
#   5. uploads archive unpacks and holds the recorded file count (and data.tar.gz, boardroom memory, when present)
#   6. scripts/golden_path_check.py (repo structural check — it checks the code
#      the restored data will run under, not the data itself)
#
# Required env:
#   AGE_IDENTITY_FILE      path to the age private key (bring it for the drill,
#                          delete it after — it must not stay on the server)
# Optional:
#   BACKUP_RCLONE_REMOTE   where to fetch the newest archive when none is given
#   BACKEND_IMAGE          default agentic-cfo-backend:${IMAGE_TAG:-latest}
#
# Exit 0 = the backup restores. Anything else = treat backups as broken.
set -Eeuo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f .env ]]; then
  # Only the keys this script needs (the .env is not shell-quoted: never `source` it). IMAGE_TAG matters:
  # the stack's images are tagged with it, and without it the drill would look for `...:latest`.
  for key in BACKUP_RCLONE_REMOTE IMAGE_TAG POSTGRES_APP_USER; do
    if [[ -z "${!key:-}" ]]; then
      line="$(grep -E "^${key}=" .env | tail -n1 | tr -d '\r' || true)"
      [[ -n "$line" ]] && export "$key=${line#*=}"
    fi
  done
fi
: "${AGE_IDENTITY_FILE:?AGE_IDENTITY_FILE (age private key file) is not set}"
[[ -r "$AGE_IDENTITY_FILE" ]] || { echo "drill: cannot read $AGE_IDENTITY_FILE" >&2; exit 2; }
BACKEND_IMAGE="${BACKEND_IMAGE:-agentic-cfo-backend:${IMAGE_TAG:-latest}}"

for bin in docker age sha256sum tar; do
  command -v "$bin" >/dev/null || { echo "drill: missing '$bin'" >&2; exit 2; }
done

log()  { printf '%s drill: %s\n' "$(date -u +%FT%TZ)" "$*"; }
fail() { printf '%s drill: FAIL %s\n' "$(date -u +%FT%TZ)" "$*" >&2; FAILED=1; }
FAILED=0

ID="drill-$$-$(date +%s)"
NET="$ID-net"
PG="$ID-pg"
PGPASS="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
WORK="$(mktemp -d)"
cleanup() {
  docker rm -f "$PG" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

# ── 1. Fetch, verify, decrypt ────────────────────────────────────────────────
ARCHIVE="${1:-}"
if [[ -z "$ARCHIVE" ]]; then
  : "${BACKUP_RCLONE_REMOTE:?give an archive path or set BACKUP_RCLONE_REMOTE}"
  command -v rclone >/dev/null || { echo "drill: missing 'rclone'" >&2; exit 2; }
  newest="$(rclone lsf --include 'aicfo-*.tar.age' "$BACKUP_RCLONE_REMOTE/" | sort | tail -n1)"
  [[ -n "$newest" ]] || { echo "drill: no archives on $BACKUP_RCLONE_REMOTE" >&2; exit 1; }
  rclone copy --include "$newest" --include "$newest.sha256" "$BACKUP_RCLONE_REMOTE/" "$WORK/"
  ARCHIVE="$WORK/$newest"
fi
[[ -f "$ARCHIVE" ]] || { echo "drill: $ARCHIVE not found" >&2; exit 1; }
log "archive $(basename "$ARCHIVE")"

if [[ -f "$ARCHIVE.sha256" ]]; then
  (cd "$(dirname "$ARCHIVE")" && sha256sum -c "$(basename "$ARCHIVE").sha256") \
    || { echo "drill: archive checksum mismatch" >&2; exit 1; }
else
  log "no .sha256 beside the archive — skipping transport checksum"
fi

age -d -i "$AGE_IDENTITY_FILE" "$ARCHIVE" | tar -C "$WORK" -xf -
B="$(find "$WORK" -mindepth 1 -maxdepth 1 -type d -name 'aicfo-*' | head -n1)"
[[ -n "$B" && -f "$B/MANIFEST" ]] || { echo "drill: archive has no MANIFEST" >&2; exit 1; }
(cd "$B" && grep -E '^[0-9a-f]{64}  ' MANIFEST | sha256sum -c --quiet) \
  || { echo "drill: contents do not match MANIFEST checksums" >&2; exit 1; }
log "decrypted; MANIFEST checksums match"

# ── 2. Empty Postgres, restore ───────────────────────────────────────────────
docker network create --internal "$NET" >/dev/null
docker run -d --name "$PG" --network "$NET" \
  -e POSTGRES_USER=aicfo -e POSTGRES_DB=aicfo -e POSTGRES_PASSWORD="$PGPASS" \
  pgvector/pgvector:pg16 >/dev/null
# Ready means answering on TCP, not on the unix socket: the image's entrypoint runs a temporary
# server during initdb that listens on the socket only, and a socket check passes there and then
# fails a moment later when that server stops ("postgres did not start", seen in CI). The real
# server listens on TCP; two consecutive answers rule out a check that landed on the switch-over.
pg_up() { docker exec "$PG" pg_isready -h 127.0.0.1 -U aicfo -d aicfo >/dev/null 2>&1; }
ok_in_a_row=0
for _ in $(seq 1 90); do
  if pg_up; then ok_in_a_row=$((ok_in_a_row + 1)); else ok_in_a_row=0; fi
  [[ $ok_in_a_row -ge 2 ]] && break
  sleep 1
done
[[ $ok_in_a_row -ge 2 ]] || { echo "drill: postgres did not start" >&2; exit 1; }

psql_q() { docker exec "$PG" psql -U aicfo -d aicfo -At -F $'\t' -c "$1"; }

# The application role must exist before the restore: the dump's GRANT statements name it, and --exit-on-error stops on
# the first one that cannot be applied. Just the role: the grants are what the dump has to bring back.
APP_USER="${POSTGRES_APP_USER:-aicfo_app}"
psql_q "CREATE ROLE \"$APP_USER\" LOGIN PASSWORD '$PGPASS' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS" >/dev/null

docker exec -i "$PG" pg_restore -U aicfo -d aicfo --no-owner --exit-on-error < "$B/db.dump"
log "pg_restore ok"

# ── 2b. The application role's grants came back with the dump ────────────────
short="$(psql_q "
  SELECT count(*) FROM information_schema.tables t
  WHERE t.table_schema = 'public' AND t.table_type = 'BASE TABLE'
    AND NOT (has_table_privilege('$APP_USER', format('%I.%I', t.table_schema, t.table_name), 'SELECT')
         AND has_table_privilege('$APP_USER', format('%I.%I', t.table_schema, t.table_name), 'INSERT')
         AND has_table_privilege('$APP_USER', format('%I.%I', t.table_schema, t.table_name), 'UPDATE')
         AND has_table_privilege('$APP_USER', format('%I.%I', t.table_schema, t.table_name), 'DELETE'));")"
[[ "$short" == 0 ]] || fail "$short table(s) lack SELECT/INSERT/UPDATE/DELETE for $APP_USER after the restore"
[[ "$(psql_q "SELECT has_schema_privilege('$APP_USER', 'public', 'CREATE')")" == f ]] \
  || fail "$APP_USER can CREATE in schema public after the restore"
[[ "$(psql_q "SELECT count(*) FROM pg_default_acl WHERE defaclnamespace = 'public'::regnamespace")" -ge 2 ]] \
  || fail "the default privileges (what future migrations grant $APP_USER) are missing after the restore"
[[ "$FAILED" -ne 0 ]] || log "application role $APP_USER: DML on every table, no CREATE, default privileges restored"

# ── 3. alembic current ───────────────────────────────────────────────────────
alembic_in_image() {
  docker run --rm --network "$NET" \
    -e USE_SQLITE=false -e POSTGRES_HOST="$PG" -e POSTGRES_PORT=5432 \
    -e POSTGRES_USER=aicfo -e POSTGRES_DB=aicfo -e POSTGRES_PASSWORD="$PGPASS" \
    -e REDIS_URL=redis://unused:6379/0 \
    "$BACKEND_IMAGE" alembic "$@"
}
expected_rev="$(tr -d '[:space:]' < "$B/alembic_version.txt")"
current_out="$(alembic_in_image current 2>&1)" || { echo "$current_out" >&2; fail "alembic current errored"; }
heads_out="$(alembic_in_image heads 2>&1)" || { echo "$heads_out" >&2; fail "alembic heads errored"; }
while IFS= read -r l; do echo "  alembic current: $l"; done <<<"$current_out"
if [[ -z "$expected_rev" ]]; then
  fail "backup recorded no alembic revision"
elif ! grep -q "$expected_rev" <<<"$current_out"; then
  fail "restored revision is not the backed-up one ($expected_rev)"
elif ! grep -q "$expected_rev" <<<"$heads_out"; then
  log "WARN restored revision $expected_rev is not a head of $BACKEND_IMAGE — the image is newer; 'alembic upgrade head' would run on restore"
else
  log "alembic current = $expected_rev (head of $BACKEND_IMAGE)"
fi

# ── 4. Row counts vs manifest ────────────────────────────────────────────────
psql_q "
  SELECT table_name,
         (xpath('/row/c/text()',
                query_to_xml(format('SELECT count(*) AS c FROM %I.%I',
                                    table_schema, table_name), false, true, '')))[1]::text
  FROM information_schema.tables
  WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
  ORDER BY table_name;" > "$WORK/restored_counts.tsv"

printf '  %-40s %12s %12s\n' table backed_up restored
drift=0
while IFS=$'\t' read -r table want; do
  got="$(awk -F'\t' -v t="$table" '$1==t {print $2}' "$WORK/restored_counts.tsv")"
  printf '  %-40s %12s %12s\n' "$table" "$want" "${got:-MISSING}"
  if [[ -z "$got" ]]; then
    fail "table $table missing after restore"
  elif [[ "$want" -gt 0 && "$got" -eq 0 ]]; then
    fail "table $table had $want rows, restored empty"
  elif [[ "$want" != "$got" ]]; then
    drift=$((drift + 1))
  fi
done < "$B/row_counts.tsv"
[[ "$drift" -eq 0 ]] || log "WARN $drift table(s) differ slightly — rows written between the count and pg_dump (see backup.sh)"

# ── 5. Uploads ───────────────────────────────────────────────────────────────
mkdir -p "$WORK/uploads-restore"
tar -C "$WORK/uploads-restore" -xzf "$B/uploads.tar.gz"
got_files="$(find "$WORK/uploads-restore" -type f | wc -l | tr -d ' ')"
want_files="$(tr -d '[:space:]' < "$B/uploads_file_count.txt")"
if [[ "$got_files" != "$want_files" ]]; then
  fail "uploads: $got_files files restored, manifest says $want_files"
else
  log "uploads: $got_files files"
fi

# ── 5b. Boardroom memory (/app/data) ─────────────────────────────────────────
# Archives made before data.tar.gz existed have none: that is a warning, not a failure.
if [[ -f "$B/data.tar.gz" ]]; then
  mkdir -p "$WORK/data-restore"
  tar -C "$WORK/data-restore" -xzf "$B/data.tar.gz"
  got_data="$(find "$WORK/data-restore" -type f | wc -l | tr -d ' ')"
  want_data="$(tr -d '[:space:]' < "$B/data_file_count.txt")"
  if [[ "$got_data" != "$want_data" ]]; then
    fail "data: $got_data files restored, manifest says $want_data"
  else
    log "data (boardroom memory): $got_data files"
  fi
else
  log "WARN archive has no data.tar.gz (made before the boardroom volume existed)"
fi

# ── 6. Golden path (structural) ──────────────────────────────────────────────
if command -v python3 >/dev/null; then
  python3 scripts/golden_path_check.py || fail "scripts/golden_path_check.py"
else
  fail "python3 not found — cannot run scripts/golden_path_check.py"
fi

if [[ "$FAILED" -ne 0 ]]; then
  log "RESULT: FAILED — do not rely on this backup"
  exit 1
fi
log "RESULT: OK — $(basename "$ARCHIVE") restores"
