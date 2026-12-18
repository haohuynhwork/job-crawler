# Job crawler: FastAPI + RabbitMQ workers + OpenSearch, React/TanStack web.
# Run `make` for the list. Typical first run: make setup → make dev (3 terminals: api, worker, web).

API     := cd api &&
WEB     := cd web &&
COMPOSE := docker compose

.DEFAULT_GOAL := help
.PHONY: help setup env install infra infra-down infra-logs tools dev api worker web crawl reindex \
	test lint fmt check build demo-board clean

help: ## Show this help
	@awk '/^## --- / { t = $$0; gsub(/^## --- | ---$$/, "", t); printf "\n\033[1m%s\033[0m\n", t; next } \
	  match($$0, /^[a-zA-Z0-9_.-]+:.*## /) { \
	  match($$0, /^[a-zA-Z0-9_.-]+/); n = substr($$0, 1, RLENGTH); \
	  d = $$0; sub(/.*## /, "", d); printf "  \033[36m%-12s\033[0m %s\n", n, d }' $(MAKEFILE_LIST)

## --- Setup ---
setup: env install infra ## First run: .env, dependencies, infrastructure

env: ## Create .env from .env.example (never overwrites)
	@if [ -f .env ]; then echo ".env already exists"; else cp .env.example .env && echo "Created .env"; fi

install: ## Install Python (uv) and web (pnpm) dependencies
	$(API) uv sync
	$(WEB) pnpm install

## --- Infrastructure ---
infra: ## Start Postgres, RabbitMQ and OpenSearch (waits until healthy)
	$(COMPOSE) up -d --wait

infra-down: ## Stop the infrastructure (data volumes are kept)
	$(COMPOSE) down

infra-logs: ## Follow infrastructure logs
	$(COMPOSE) logs -f

tools: ## Also start OpenSearch Dashboards → http://localhost:5603
	$(COMPOSE) --profile tools up -d

## --- Run (one per terminal) ---
api: ## FastAPI with reload → http://localhost:8000/docs
	$(API) uv run uvicorn app.main:app --reload --port 8000

worker: ## Crawl worker (run more for parallel hosts)
	$(API) uv run python -m app.worker

web: ## Web app → http://localhost:5174
	$(WEB) pnpm dev

crawl: ## Crawl a source: make crawl source=demo
	@curl -sS -X POST http://localhost:8000/api/sources/$(or $(source),demo)/crawl; echo

reindex: ## Rebuild the OpenSearch index from Postgres
	$(API) uv run python -m app.reindex

## --- Quality ---
test: ## Python tests
	$(API) uv run pytest -q

lint: ## Lint Python (ruff) and web (oxlint)
	$(API) uv run ruff check app tests
	$(WEB) pnpm lint

fmt: ## Format Python
	$(API) uv run ruff format app tests fixtures

check: lint test ## Lint + test + type-check/build the web app
	$(WEB) pnpm build

build: ## Production build of the web app (web/dist)
	$(WEB) pnpm build

demo-board: ## Regenerate the offline demo job board fixtures
	$(API) uv run python fixtures/build_demo_board.py

clean: ## Remove build output and caches
	rm -rf web/dist api/.pytest_cache api/.ruff_cache
