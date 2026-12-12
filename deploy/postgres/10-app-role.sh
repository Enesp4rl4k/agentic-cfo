#!/bin/sh
# The DML-only application role (docs/ops/runbook.md, §7). Idempotent: safe to run again.
#
#   * New deployment: docker-compose.prod.yml mounts this file into /docker-entrypoint-initdb.d/, so the postgres
#     image runs it ONCE, on an empty data volume, right after creating the database and the owner role.
#   * Existing volume (upgrade): the init directory is not read again; run it by hand once, as the owner:
#       docker compose -f docker-compose.prod.yml exec -T postgres sh /docker-entrypoint-initdb.d/10-app-role.sh
#     and after any restore into a database whose cluster does not have the role yet (the dump carries the grants,
#     not the role: roles live outside a database dump).
#
# Needs in the environment: POSTGRES_USER (the owner; the image sets it), POSTGRES_DB, POSTGRES_APP_USER,
# POSTGRES_APP_PASSWORD. Runs as the owner over the local socket, so no password is needed for the owner.
#
# What the application role gets: LOGIN, CONNECT on the database, USAGE on schema public, SELECT/INSERT/UPDATE/DELETE
# on every table and USAGE/SELECT on every sequence there (and, through ALTER DEFAULT PRIVILEGES, on every one the
# owner creates later: that is what keeps new migrations working). No superuser, CREATEDB, CREATEROLE, REPLICATION or
# BYPASSRLS, no CREATE on any schema, no TRUNCATE/REFERENCES/TRIGGER. The owner keeps everything: it owns the schema,
# runs Alembic and pg_dump.
app_role_bootstrap() (
  set -eu
  : "${POSTGRES_USER:?POSTGRES_USER is not set}" "${POSTGRES_DB:?POSTGRES_DB is not set}"
  : "${POSTGRES_APP_USER:?POSTGRES_APP_USER is not set}" "${POSTGRES_APP_PASSWORD:?POSTGRES_APP_PASSWORD is not set}"
  [ "$POSTGRES_APP_USER" != "$POSTGRES_USER" ] \
    || { echo "app-role: POSTGRES_APP_USER must differ from POSTGRES_USER (the owner)" >&2; exit 1; }
  # \getenv: the password never appears on a command line.
  psql -v ON_ERROR_STOP=1 -X --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_user POSTGRES_APP_USER
\getenv app_password POSTGRES_APP_PASSWORD
SELECT current_user AS owner, current_database() AS db \gset

SELECT format('CREATE ROLE %I LOGIN', :'app_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user') \gexec
SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
              :'app_user', :'app_password') \gexec

SELECT format('GRANT CONNECT ON DATABASE %I TO %I', :'db', :'app_user') \gexec
-- Nobody but the owner creates objects in public (PG 15+ already does this; older volumes did not).
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
SELECT format('REVOKE CREATE ON SCHEMA public FROM %I', :'app_user') \gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'app_user') \gexec

-- What exists now (an upgraded volume) ...
SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO %I', :'app_user') \gexec
SELECT format('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO %I', :'app_user') \gexec
-- ... and what the owner creates from now on (every later migration).
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I',
              :'owner', :'app_user') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO %I',
              :'owner', :'app_user') \gexec
SQL
  echo "app-role: role ${POSTGRES_APP_USER} ready on ${POSTGRES_DB} (owner ${POSTGRES_USER})"
)
app_role_bootstrap
