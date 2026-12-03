#!/bin/sh
# The assistant's corner of the database, used by the AI service:
# - an owner role with the "agent" schema (its saved runs and the mock Jira's tickets) and the
#   "company" schema (each workspace's sample business data); the AI service migrates both;
# - a reader role for the assistant's SQL tool: SELECT on the company schema and nothing else.
#   Row-level security limits it to the workspace the AI service sets for each query.
# Neither role can read core's tables.
# Runs when the data volume is first initialised. Safe to run again (`make agent-setup`).
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set agent_user="$POSTGRES_AGENT_USER" \
  --set agent_password="$POSTGRES_AGENT_PASSWORD" \
  --set reader_user="$POSTGRES_AGENT_READER_USER" \
  --set reader_password="$POSTGRES_AGENT_READER_PASSWORD" \
  --set db="$POSTGRES_DB" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', :'agent_user')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'agent_user') \gexec
ALTER ROLE :"agent_user" PASSWORD :'agent_password';
SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS', :'reader_user')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'reader_user') \gexec
ALTER ROLE :"reader_user" PASSWORD :'reader_password';
GRANT CONNECT ON DATABASE :"db" TO :"agent_user", :"reader_user";

CREATE SCHEMA IF NOT EXISTS agent AUTHORIZATION :"agent_user";
CREATE SCHEMA IF NOT EXISTS company AUTHORIZATION :"agent_user";
ALTER ROLE :"agent_user" SET search_path = agent;

-- The reader sees only the company schema, read-only, including tables created later.
GRANT USAGE ON SCHEMA company TO :"reader_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"agent_user" IN SCHEMA company GRANT SELECT ON TABLES TO :"reader_user";
GRANT SELECT ON ALL TABLES IN SCHEMA company TO :"reader_user";
ALTER ROLE :"reader_user" SET search_path = company;
ALTER ROLE :"reader_user" SET default_transaction_read_only = on;
ALTER ROLE :"reader_user" SET statement_timeout = '5s';
SQL
