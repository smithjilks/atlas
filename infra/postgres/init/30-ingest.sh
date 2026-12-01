#!/bin/sh
# The ingest worker's own corner of the database: a login role that owns the "ingest" schema and
# has no access to core's tables. The worker migrates its schema itself, as that role.
# Runs when the data volume is first initialised. Safe to run again on an existing database.
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set ingest_user="$POSTGRES_INGEST_USER" \
  --set ingest_password="$POSTGRES_INGEST_PASSWORD" \
  --set db="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', :'ingest_user')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'ingest_user') \gexec
ALTER ROLE :"ingest_user" PASSWORD :'ingest_password';
GRANT CONNECT ON DATABASE :"db" TO :"ingest_user";
CREATE SCHEMA IF NOT EXISTS ingest AUTHORIZATION :"ingest_user";
ALTER ROLE :"ingest_user" SET search_path = ingest;
SQL
