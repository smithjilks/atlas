# Atlas developer commands. Run `make` or `make help` to list them.

SHELL         := /bin/bash
.SHELLFLAGS   := -eu -o pipefail -c
.DEFAULT_GOAL := help

COMPOSE     := docker compose
PY_SERVICES := ai-service ingest-worker
# Services are generated on different days; targets skip ones that don't exist yet.
HAS_GATEWAY := $(wildcard gateway/pom.xml)
HAS_WEB     := $(wildcard web/package.json)

.PHONY: help env up down clean ps logs test lint fmt \
        test-python lint-python fmt-python \
        test-gateway lint-gateway fmt-gateway \
        test-web lint-web fmt-web

help: ## List available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

## ---------- Infrastructure ----------

env: .env ## Create .env from .env.example if it doesn't exist

.env:
	cp .env.example .env
	@echo "Created .env from .env.example; change the secrets before sharing anything."

up: .env ## Start infrastructure and wait until every service is healthy
	$(COMPOSE) up -d --wait --wait-timeout 180
	@$(COMPOSE) ps

down: ## Stop infrastructure (keeps data volumes)
	$(COMPOSE) down

clean: ## Stop infrastructure and delete all data volumes
	$(COMPOSE) down -v --remove-orphans

ps: ## Show infrastructure status
	$(COMPOSE) ps

logs: ## Follow logs; one service with `make logs s=kafka`
	$(COMPOSE) logs -f $(s)

## ---------- Quality gates (all services) ----------

test: test-python test-gateway test-web ## Run every service's tests

lint: lint-python lint-gateway lint-web ## Run every linter and format check

fmt: fmt-python fmt-gateway fmt-web ## Auto-format every service

## ---------- Python services ----------

test-python: ## Test the Python services
	@for svc in $(PY_SERVICES); do echo "==> $$svc"; uv run --directory $$svc pytest; done

lint-python: ## Lint and format-check the Python services
	@for svc in $(PY_SERVICES); do echo "==> $$svc"; \
		uv run --directory $$svc ruff check . && uv run --directory $$svc ruff format --check .; done

fmt-python: ## Format the Python services
	@for svc in $(PY_SERVICES); do echo "==> $$svc"; \
		uv run --directory $$svc ruff check --fix . && uv run --directory $$svc ruff format .; done

## ---------- Gateway (Spring Boot) ----------

test-gateway: ## Test the gateway
ifneq ($(HAS_GATEWAY),)
	cd gateway && ./mvnw -B verify
else
	@echo "==> gateway not generated yet, skipping"
endif

lint-gateway: ## Format-check the gateway (Spotless)
ifneq ($(HAS_GATEWAY),)
	cd gateway && ./mvnw -B spotless:check
else
	@echo "==> gateway not generated yet, skipping"
endif

fmt-gateway: ## Format the gateway (Spotless)
ifneq ($(HAS_GATEWAY),)
	cd gateway && ./mvnw -B spotless:apply
else
	@echo "==> gateway not generated yet, skipping"
endif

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
