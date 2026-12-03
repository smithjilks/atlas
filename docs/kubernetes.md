# Kubernetes

Compose stays the development environment. Kubernetes is for staging and demos, and the shape a
production deployment would take. Both run the same images with the same environment variable
names; only the addresses differ.

The Helm chart is in `deploy/helm/atlas`:

| File | What it's for |
| --- | --- |
| `values.yaml` | Defaults: every application, and the stores as single-replica StatefulSets |
| `values-dev.yaml` | Local k3d: images built by compose, every store in the cluster, Jaeger, development secrets |
| `values-prod.yaml` | Images from GHCR, managed stores, a Secret created outside the chart, autoscaling, TLS |

## Running it locally (k3d)

Needs [k3d](https://k3d.io), Helm and kubectl.

```bash
make k8s-up       # creates the k3d cluster "atlas" and deploys (first start downloads models)
make k8s-deploy   # rebuild the images, load them into the cluster and upgrade the release
make k8s-down     # delete the cluster
```

The web app is at http://atlas.localhost:8088. Every target uses the `k3d-atlas` context
explicitly, never kubectl's current context. For traces:
`kubectl --context k3d-atlas -n atlas port-forward svc/jaeger 16686`. Compose and k3d both need
several GB of memory, so stop one (`make down`) before starting the other.

## What's in the chart

**Applications** (one Deployment and Service each; the worker has no Service):

- Requests and memory limits sized from compose. The CPU limit is left off, so a busy pod is
  throttled only by its node.
- Probes:
  - gateway and core use Spring Boot's liveness and readiness groups;
  - the AI service and the web app use an HTTP check;
  - a startup probe allows the AI service up to 20 minutes (`startupSeconds`) to download its models on first
    start.
- Each pod waits in an init container until the stores it needs accept connections.
- Service links are off (`enableServiceLinks: false`). Kubernetes would otherwise set
  `CORE_PORT=tcp://…`-style variables for every Service, which clash with Atlas's own settings.
- Pods run as non-root (UID 10001; the web app as 1000), with no privilege escalation and every
  capability dropped.
- The gateway and AI service scale on CPU (a HorizontalPodAutoscaler at 70%) when
  `autoscaling.enabled` is set, as in production.
- One Ingress sends everything to the web app; the web app calls the gateway inside the cluster.

**No Consul.** The `k8s` Spring profile (`SPRING_PROFILES_ACTIVE=k8s`) turns Consul off.
- The gateway's `lb://core` and `lb://ai-service` routes then resolve to fixed addresses, `CORE_URL` and `AI_SERVICE_URL`. These are the Service DNS names.
- Kubernetes load-balances across the pods behind each Service, and readiness probes take the place of Consul's health checks.
- The AI service skips registration (`ATLAS_AI_CONSUL_ENABLED=false`).

**Stores** (`deps.enabled`; off in production):
- Postgres, Redis, Qdrant, Kafka and the object store run as plain single-replica StatefulSets, each with a PersistentVolumeClaim. No operators.
- Kafka Connect and Mailpit run as Deployments.
- The Postgres init scripts and the Debezium connector come from `infra/` through symlinks in `files/`, so compose and the chart share one copy.
- Jobs create the Kafka topics, register the outbox connector and create the bucket. They are named per release revision, so every `helm upgrade` runs them again (each is idempotent).

**Configuration:**
- A ConfigMap holds the shared settings (`config`).
- A Secret holds the credentials (`secrets`). Production sets `existingSecret` to a Secret managed outside the chart.

## Production

`values-prod.yaml` expects:
- the images and chart of a release. Pushing a tag `v1.2.3` runs the **Release** workflow, which pushes the images tagged `1.2.3` and the chart to `oci://ghcr.io/smithjilks/charts/atlas` (version 1.2.3). Install it with `helm upgrade --install atlas oci://ghcr.io/smithjilks/charts/atlas --version 1.2.3 -f values-prod.yaml`, and the chart uses the images of its own version;
- managed Postgres (with logical replication for Debezium), Redis, Kafka (with Connect), Qdrant and S3. Their addresses go in `config`;
- a Secret named `atlas-secrets` with the keys listed in `values.yaml`;
- an OpenTelemetry Collector at `otel-collector.observability:4318`.

Fine-tuned embedding models (`make train`) aren't in the images. Production uses the base model until a model is published to a registry or baked into the images.

## CI

| Workflow | When | What |
| --- | --- | --- |
| CI, `chart` job | Pull requests touching `deploy/` or `infra/` | `helm lint`, then every rendered object validated with kubeconform against the Kubernetes 1.33 schemas |
| Images | By hand | Builds each image, scans it with Trivy (fails on fixable HIGH or CRITICAL findings) and pushes it to GHCR |
| Release | A `v*.*.*` tag | Runs Images with the version as tag, pushes the chart to GHCR as an OCI chart, and creates a GitHub release with the version's CHANGELOG section |
| Kubernetes smoke test | By hand | Installs the chart on a kind cluster with the dev values and checks every application answers through its Service |
