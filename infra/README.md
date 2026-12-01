# infra

Local infrastructure for development, run with Docker Compose from the repo root (`make up`).
Kubernetes/Helm manifests will live here.

- `postgres/init/`: runs when the Postgres volume is first created. `10-app-role.sh` creates the
  role the applications log in as; `20-cdc.sh` creates the role Debezium streams changes as and
  the empty `atlas_outbox` publication (core's migrations add the outbox table to it).
- `debezium/`: the outbox connector, registered with Kafka Connect by the `connect-init` job on
  every `make up`.

## Document events

core writes events to its `outbox_events` table in the same transaction as the change they
describe. Debezium reads committed inserts from the write-ahead log and its outbox event router
publishes each one to `atlas.<aggregate_type>.events` (for example `atlas.document.events`):

- key: the aggregate id, so one document's events stay in one partition, in order;
- value: the event payload, JSON;
- headers: `id` (the event id, for de-duplication), `eventType`, `tenantId`.

Delivery is at least once: after a crash Debezium may resend events it had already published, so
consumers must be idempotent. Read the topic with:

```bash
docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 \
  --topic atlas.document.events --from-beginning --property print.key=true --property print.headers=true
```

The replication slot `atlas_outbox` holds write-ahead log until Debezium has read it, so a
stopped Connect makes Postgres keep WAL. `make clean` (or dropping the slot) releases it.
