# Atlas developer commands. Run `make` or `make help` to list them.

SHELL         := /bin/bash
.SHELLFLAGS   := -eu -o pipefail -c
.DEFAULT_GOAL := help

COMPOSE     := docker compose
PY_SERVICES := ai-service ingest-worker eval train
# Services are generated on different days; targets skip ones that don't exist yet.
JAVA_SERVICES := $(patsubst %/pom.xml,%,$(wildcard gateway/pom.xml core/pom.xml))
HAS_WEB       := $(wildcard web/package.json)

.PHONY: help env up infra down clean cdc-setup agent-setup connector ps logs seed test lint fmt \
        test-python lint-python fmt-python eval eval-all eval-baseline eval-retrieval eval-costs eval-graph eval-review eval-check load-test demo-gif \
        train-pairs train reindex reindex-status reindex-promote reindex-rollback reindex-retire \
        test-java lint-java fmt-java \
        test-web lint-web fmt-web \
        k8s-up k8s-deploy k8s-down k8s-lint

help: ## List available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  \033[36m%-17s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

## ---------- Infrastructure ----------

env: .env ## Create .env from .env.example if it doesn't exist

.env:
	cp .env.example .env
	@echo "Created .env from .env.example; change the secrets before sharing anything."

# Everything compose runs except the applications built from this repo.
APPS  := core gateway ai-service ingest-worker web
INFRA  = $(filter-out $(APPS),$(shell $(COMPOSE) config --services 2>/dev/null))

up: .env ## Build the application images and start everything (first start downloads models)
	$(COMPOSE) up -d --build --wait --wait-timeout 900
	@$(COMPOSE) ps

infra: .env ## Start only the infrastructure, to run the applications on the host
	$(COMPOSE) up -d --wait --wait-timeout 180 $(INFRA)
	@$(COMPOSE) ps

down: ## Stop everything (keeps data volumes)
	$(COMPOSE) down

clean: ## Stop everything and delete all data volumes
	$(COMPOSE) down -v --remove-orphans

cdc-setup: ## Create the Debezium role and publication in an existing database (new volumes get them on first start)
	$(COMPOSE) exec -T postgres sh /docker-entrypoint-initdb.d/20-cdc.sh

agent-setup: ## Create the assistant's database roles and schemas in an existing database (new volumes get them on first start)
	$(COMPOSE) exec -T postgres sh /docker-entrypoint-initdb.d/40-agent.sh

connector: ## Show the outbox connector's status in Kafka Connect
	@curl -fs http://localhost:$${CONNECT_PORT:-8083}/connectors/atlas-outbox/status; echo

seed: ## Upload the sample documents into two workspaces (needs gateway, core and worker running)
	python3 infra/seed/seed.py

ps: ## Show container status
	$(COMPOSE) ps

logs: ## Follow logs; one service with `make logs s=kafka`
	$(COMPOSE) logs -f $(s)

## ---------- Quality gates (all services) ----------

test: test-python test-java test-web ## Run every service's tests

lint: lint-python lint-java lint-web ## Run every linter and format check

fmt: fmt-python fmt-java fmt-web ## Auto-format every service

## ---------- Python services ----------

test-python: ## Test the Python services
	@for svc in $(PY_SERVICES); do echo "==> $$svc"; uv run --directory $$svc pytest; done

lint-python: ## Lint and format-check the Python services
	@for svc in $(PY_SERVICES); do echo "==> $$svc"; \
		uv run --directory $$svc ruff check . && uv run --directory $$svc ruff format --check .; done

fmt-python: ## Format the Python services
	@for svc in $(PY_SERVICES); do echo "==> $$svc"; \
		uv run --directory $$svc ruff check --fix . && uv run --directory $$svc ruff format .; done

## ---------- Evaluation ----------

EVAL_SAMPLE ?= 30

eval: ## Score the CI sample of the golden set (needs ANTHROPIC_API_KEY); writes eval/reports/
	uv run --directory eval atlas-eval run --sample $(EVAL_SAMPLE)

eval-all: ## Score the whole golden set (several times the cost of the sample)
	uv run --directory eval atlas-eval run

eval-baseline: ## Score the CI sample and save it as the baseline the gate compares with
	uv run --directory eval atlas-eval run --sample $(EVAL_SAMPLE) --name baseline
	cp eval/reports/baseline.json eval/baseline.json

eval-retrieval: ## Measure retrieval alone, free (no model calls); s="graph=true" q=multi-hop|all
	uv run --directory eval atlas-eval retrieval --questions $(or $(q),golden) $(foreach x,$(s),--set $(x))

eval-costs: ## Cost per question and latency with and without the answer cache and fast model, free (needs Redis)
	uv run --directory eval atlas-eval costs --asks $(or $(asks),300) --json reports/cost-latency.json

load-test: ## Load-test Ask through the gateway with k6 (needs the stack and `make seed`); vus=20 duration=2m
	docker run --rm -i --network host -e VUS=$(or $(vus),20) -e DURATION=$(or $(duration),2m) \
		-e ATLAS_GATEWAY_URL=$${ATLAS_GATEWAY_URL:-http://localhost:8080} -e STAND_IN_URL \
		grafana/k6:2.4.0 run - < infra/load/ask.js

demo-gif: ## Record the demo in a browser and write docs/demo.gif (needs the app and `make seed`); url=http://localhost:3000
	cd web && DEMO_URL=$(or $(url),http://localhost:3000) pnpm exec playwright test -c demo/playwright.config.ts
	ffmpeg -loglevel error -y -i "$$(ls -t web/demo/recording/*/video.webm | head -1)" \
		-vf "fps=5,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=32:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" \
		docs/demo.gif

## ---------- Embedding model ----------

train-pairs: ## Write training queries for every corpus passage with Claude Haiku (needs ANTHROPIC_API_KEY; about 2 cents)
	uv run --directory train atlas-train pairs

train: ## Fine-tune the embedding model on the pairs and write its model card; free, about 6 min on CPU
	uv run --directory train atlas-train finetune

reindex: ## Build the next index version with a fine-tuned model: make reindex model=atlas-bge-small-ft-<digest>
	$(COMPOSE) exec ingest-worker atlas-reindex build --model /models/$(model)

reindex-status: ## List the index versions and which one is live
	$(COMPOSE) exec ingest-worker atlas-reindex status

reindex-promote: ## Switch searches to the next index version
	$(COMPOSE) exec ingest-worker atlas-reindex promote

reindex-rollback: ## Switch searches back to the previous index version
	$(COMPOSE) exec ingest-worker atlas-reindex rollback

reindex-retire: ## Delete the previous index version once the live one has proved itself (no rollback after)
	$(COMPOSE) exec ingest-worker atlas-reindex retire

eval-graph: ## Extract entities for corpus chunks with no saved extraction (needs ANTHROPIC_API_KEY)
	uv run --directory eval atlas-eval graph

eval-review: ## Accept, edit or reject golden-set candidates
	uv run --directory eval atlas-eval review

eval-check: ## Validate the golden set against the corpus
	uv run --directory eval atlas-eval check

## ---------- Java services (gateway, core) ----------

test-java: ## Test the Java services
	@$(call for_java,./mvnw -B verify)

lint-java: ## Format-check the Java services (Spotless)
	@$(call for_java,./mvnw -B spotless:check)

fmt-java: ## Format the Java services (Spotless)
	@$(call for_java,./mvnw -B spotless:apply)

# Runs a command in each generated Java service, or says there are none yet.
define for_java
	if [ -z "$(JAVA_SERVICES)" ]; then echo "==> no Java services generated yet, skipping"; fi; \
	for svc in $(JAVA_SERVICES); do echo "==> $$svc"; (cd $$svc && $(1)); done
endef

## ---------- Web (Next.js) ----------

test-web: ## Type-check and build the web app
ifneq ($(HAS_WEB),)
	pnpm -C web exec tsc --noEmit && pnpm -C web build
else
	@echo "==> web not generated yet, skipping"
endif

lint-web: ## Lint the web app
ifneq ($(HAS_WEB),)
	pnpm -C web lint
else
	@echo "==> web not generated yet, skipping"
endif

fmt-web: ## Fix lint issues in the web app
ifneq ($(HAS_WEB),)
	pnpm -C web lint --fix
else
	@echo "==> web not generated yet, skipping"
endif

## ---------- Kubernetes (local, k3d) ----------

# Always the k3d cluster's own context, never whatever kubectl currently points at.
K8S_CLUSTER := atlas
K8S_CONTEXT := k3d-$(K8S_CLUSTER)
K8S_NS      := atlas
CHART       := deploy/helm/atlas
APP_IMAGES  := $(addprefix atlas-,$(addsuffix :dev,$(APPS)))

k8s-up: ## Create a local k3d cluster (web on http://atlas.localhost:8088) and deploy Atlas to it
	k3d cluster get $(K8S_CLUSTER) > /dev/null 2>&1 \
	  || k3d cluster create $(K8S_CLUSTER) --agents 1 -p "8088:80@loadbalancer" --wait
	$(MAKE) k8s-deploy

k8s-deploy: ## Build the images, load them into the k3d cluster and install or upgrade the chart
	$(COMPOSE) build $(APPS)
	k3d image import -c $(K8S_CLUSTER) $(APP_IMAGES)
	helm upgrade --install atlas $(CHART) --kube-context $(K8S_CONTEXT) \
	  --namespace $(K8S_NS) --create-namespace -f $(CHART)/values-dev.yaml \
	  --wait --timeout 30m
	@# The images keep the :dev tag, so restart the applications to run the ones just imported.
	kubectl --context $(K8S_CONTEXT) -n $(K8S_NS) rollout restart deployment $(APPS)
	kubectl --context $(K8S_CONTEXT) -n $(K8S_NS) rollout status deployment $(APPS) --timeout 20m
	@echo "Atlas: http://atlas.localhost:8088  Traces: kubectl --context $(K8S_CONTEXT) -n $(K8S_NS) port-forward svc/jaeger 16686"

k8s-down: ## Delete the local k3d cluster and everything in it
	k3d cluster delete $(K8S_CLUSTER)

k8s-lint: ## Lint the Helm chart and render it with the dev and prod values
	helm lint $(CHART) -f $(CHART)/values-dev.yaml
	helm lint $(CHART) -f $(CHART)/values-prod.yaml --set image.tag=lint
