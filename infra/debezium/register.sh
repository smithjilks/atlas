#!/bin/sh
# Registers (or updates) the outbox connector with Kafka Connect. PUT is idempotent, so this runs
# on every `make up`. Secrets stay out of the stored config: it refers to ${env:...} values that
# Connect resolves from its own environment.
set -eu

url="http://connect:8083/connectors/atlas-outbox/config"
status=$(curl -s -o /tmp/response -w '%{http_code}' -X PUT -H 'Content-Type: application/json' \
  --data @/debezium/atlas-outbox.json "$url")
cat /tmp/response
echo
case "$status" in
  200 | 201) echo "Connector atlas-outbox registered" ;;
  *) echo "Registering the connector failed with HTTP $status" >&2; exit 1 ;;
esac
