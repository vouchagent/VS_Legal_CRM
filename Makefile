# Vouchstone LegalCRM developer commands. Run `make help` for the list.
SITE ?= legalcrm.localhost
BENCH_DIR ?= $(abspath ..)/vouchstone-legalcrm-bench
BENCH = cd $(BENCH_DIR) && bench
PY ?= python3

.PHONY: env help setup-mac docker-up docker-down start dev-ui build test test-unit test-server lint format check demo migrate

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup-mac: ## Native macOS install: MariaDB, Redis, bench, Frappe CRM, Vouchstone LegalCRM, demo data
	./scripts/mac-setup.sh

docker-up: ## Run everything in Docker (first run ~10 min), then open http://legalcrm.localhost:8000/legalcrm
	docker compose -f docker/docker-compose.yml up

env: ## Load .env (Claude key, SMTP) into the running Docker site's encrypted settings
	docker exec vouchstone-legalcrm-frappe-1 bash -lc 'cd ~/frappe-bench && bench --site $(SITE) execute vouchstone_legalcrm.setup_env.apply'

docker-down: ## Stop the Docker stack (data is kept in volumes)
	docker compose -f docker/docker-compose.yml down

start: ## Start the native bench (web, workers, scheduler, socket.io)
	$(BENCH) start

dev-ui: ## Hot-reload the Vue front end on :8080 against the running bench
	$(BENCH) --site $(SITE) set-config ignore_csrf 1
	cd frontend && VOUCHSTONE_LEGALCRM_SITE=http://$(SITE):8000 yarn dev

build: ## Build the front end into vouchstone_legalcrm/public/frontend
	cd frontend && yarn install --check-files && yarn build

test: test-unit test-server ## Run all tests

test-unit: ## Fast framework-free tests (no site needed)
	$(PY) -m pytest

test-server: ## Integration tests on a real site (needs allow_tests)
	$(BENCH) --site $(SITE) run-tests --app vouchstone_legalcrm

lint: ## Lint Python
	ruff check .
	ruff format --check .

format: ## Auto-format Python
	ruff check . --fix
	ruff format .

check: lint test-unit build ## What CI runs before server tests

demo: ## Load demo leads, deals and a matter
	$(BENCH) --site $(SITE) execute vouchstone_legalcrm.demo.seed

migrate: ## Apply DocType changes after editing JSON
	$(BENCH) --site $(SITE) migrate
