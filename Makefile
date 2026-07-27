.DEFAULT_GOAL := up
SHELL := /bin/bash
AI := ai-service
GW := gateway

.PHONY: preflight env up dev down restart logs ps venv setup test test-ai test-gw lint lint-ai lint-gw typecheck typecheck-ai typecheck-gw fmt check e2e eval

env: .env gateway/.env

.env:
	@cp .env.example .env
	@token=$$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '='); \
	appkey="base64:$$(openssl rand -base64 32)"; \
	dbpass=$$(openssl rand -hex 16); \
	dbroot=$$(openssl rand -hex 16); \
	tmp=$$(mktemp); \
	sed -e "s#^AI_SERVICE_TOKEN=.*#AI_SERVICE_TOKEN=$$token#" \
	    -e "s#^APP_KEY=.*#APP_KEY=$$appkey#" \
	    -e "s#^DB_PASSWORD=.*#DB_PASSWORD=$$dbpass#" \
	    -e "s#^DB_ROOT_PASSWORD=.*#DB_ROOT_PASSWORD=$$dbroot#" .env > "$$tmp" && mv "$$tmp" .env; \
	echo "[env] Created .env and generated AI_SERVICE_TOKEN + APP_KEY + DB passwords"

gateway/.env: .env
	@{ echo "# GENERATED from the root .env by 'make env' — edit the root .env, this file will be overwritten."; \
	sed -e "s#^DB_HOST=mysql#DB_HOST=127.0.0.1#" \
	    -e "s#^REDIS_HOST=redis#REDIS_HOST=127.0.0.1#" \
	    -e "s#^REDIS_CLIENT=phpredis#REDIS_CLIENT=predis#" \
	    -e "s#^AI_SERVICE_URL=http://ai-service:#AI_SERVICE_URL=http://localhost:#" .env; } > gateway/.env
	@echo "[env] Generated gateway/.env from the root .env (hosts rewritten to localhost, Redis client to predis)"

preflight:
	@command -v docker >/dev/null || { echo "[preflight] ERROR: docker not in PATH — https://docs.docker.com/engine/install/"; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "[preflight] ERROR: Docker daemon unavailable — add your user to the docker group or use sudo"; exit 1; }
	@v=$$(docker compose version --short 2>/dev/null | sed 's/^v//'); \
	[ -n "$$v" ] || { echo "[preflight] ERROR: missing 'docker compose' plugin (v2) — install docker-compose-plugin from the official Docker repo"; exit 1; }; \
	maj=$${v%%.*}; rest=$${v#*.}; min=$${rest%%.*}; \
	if [ "$$maj" -lt 2 ] || { [ "$$maj" -eq 2 ] && [ "$$min" -lt 24 ]; }; then \
		echo "[preflight] ERROR: docker compose >= 2.24 required (variable interpolation in env_file), found $$v"; exit 1; \
	fi
	@command -v openssl >/dev/null || { echo "[preflight] ERROR: missing openssl — 'make env' uses it to generate secrets"; exit 1; }
	@command -v python3 >/dev/null || echo "[preflight] WARNING: missing python3 — required by 'make e2e'"
	@if command -v free >/dev/null; then \
		avail=$$(free -m | awk '/^Mem:/{print $$7}'); \
		if [ -n "$$avail" ] && [ "$$avail" -lt 8192 ]; then \
			echo "[preflight] WARNING: only $${avail}MB of free RAM — llama3.1:8b needs ~8GB; consider OLLAMA_MODEL=llama3.2:3b in .env"; \
		fi; \
	fi
	@set -a; [ -f .env ] && . ./.env; set +a; \
	for p in $${APP_PORT:-8080} $${MAILPIT_UI_PORT:-8025} $${DB_PORT:-3306} $${REDIS_PORT:-6379} $${AI_SERVICE_PORT:-8000}; do \
		if (exec 3<>/dev/tcp/127.0.0.1/$$p) 2>/dev/null; then \
			echo "[preflight] WARNING: port $$p in use — if it is not a running ai-router stack, change the port in .env"; \
		fi; \
	done; true

up: preflight env
	docker compose up -d --build

# Host-side gateway dependencies as file targets: they install only when missing
# or when the lockfile is newer — so `make dev` works from a fresh clone without
# `make setup`, and subsequent runs don't pay for composer install / npm ci.
$(GW)/vendor/autoload.php: $(GW)/composer.json $(GW)/composer.lock
	cd $(GW) && composer install --no-interaction
	@touch $@

$(GW)/node_modules/.package-lock.json: $(GW)/package.json $(GW)/package-lock.json
	cd $(GW) && npm ci

# Dev loop: stack with the overlay + gateway on the host (artisan serve :8081, Vite HMR).
# gateway-worker/-scheduler in the stack run code from the image — job changes require a rebuild.
dev: preflight env $(GW)/vendor/autoload.php $(GW)/node_modules/.package-lock.json
	COMPOSE_FILE=docker-compose.yml:docker-compose.dev.yml docker compose up -d --build
	cd $(GW) && (trap 'kill 0' INT TERM; php artisan serve --port=8081 & npm run dev & wait)

down:
	docker compose down

restart: down up

logs:
	docker compose logs -f

ps:
	docker compose ps

venv:
	python3 -m venv $(AI)/.venv && $(AI)/.venv/bin/pip install -r $(AI)/requirements-dev.txt

setup: venv env $(GW)/vendor/autoload.php $(GW)/node_modules/.package-lock.json

test: test-ai test-gw

test-ai:
	cd $(AI) && .venv/bin/python -m pytest

test-gw:
	cd $(GW) && php artisan test

lint: lint-ai lint-gw

lint-ai:
	cd $(AI) && .venv/bin/python -m ruff check .

lint-gw:
	cd $(GW) && vendor/bin/pint --test

typecheck: typecheck-ai typecheck-gw

typecheck-ai:
	cd $(AI) && .venv/bin/python -m mypy app evals tests conftest.py

typecheck-gw:
	cd $(GW) && npm run typecheck
	cd $(GW) && vendor/bin/phpstan analyse --no-progress --memory-limit=1G

fmt:
	cd $(AI) && .venv/bin/python -m ruff format .
	cd $(GW) && vendor/bin/pint

check: lint typecheck test

e2e:
	@set -a; [ -f .env ] && . ./.env; set +a; \
	python3 scripts/e2e.py

eval:
	docker compose exec -T $(if $(OLLAMA_MODEL),-e OLLAMA_MODEL="$(OLLAMA_MODEL)") ai-service python -m evals.run $(EVAL_ARGS)
	docker compose cp ai-service:/app/evals/results/. ai-service/evals/results/
