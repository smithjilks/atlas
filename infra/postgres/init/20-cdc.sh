#!/bin/sh
# Change data capture for Debezium: a login role that may stream the write-ahead log, and the
# publication it streams. The publication starts empty; core's migrations add the outbox table to
# it, so Debezium can start before core has migrated. The role reads no data through SQL: row-level
# security still applies to it, and logical decoding doesn't go through table permissions.
# Runs when the data volume is first initialised. Safe to run again on an existing database
# (`make cdc-setup`).
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set cdc_user="$POSTGRES_CDC_USER" \
  --set cdc_password="$POSTGRES_CDC_PASSWORD" \
  --set db="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN REPLICATION NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', :'cdc_user')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'cdc_user') \gexec
ALTER ROLE :"cdc_user" PASSWORD :'cdc_password';
GRANT CONNECT ON DATABASE :"db" TO :"cdc_user";
SELECT 'CREATE PUBLICATION atlas_outbox WITH (publish = ''insert'')'
  WHERE NOT EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'atlas_outbox') \gexec
SQL
