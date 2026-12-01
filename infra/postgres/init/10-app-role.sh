#!/bin/sh
# Creates the role the applications log in as. It is not a superuser and cannot bypass
# row-level security, so tenant isolation policies apply to every query it runs.
# Schema changes run as POSTGRES_USER (the owner); Liquibase grants this role its table access.
# Runs once, when the data volume is first initialised.
set -eu

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set app_user="$POSTGRES_APP_USER" \
  --set app_password="$POSTGRES_APP_PASSWORD" \
  --set db="$POSTGRES_DB" <<'SQL'
CREATE ROLE :"app_user" LOGIN PASSWORD :'app_password'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE :"db" TO :"app_user";
SQL
