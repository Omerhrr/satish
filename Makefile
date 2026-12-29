# Satish developer entrypoints.
VENV := .venv
PY := $(VENV)/bin/python
API_URL := sqlite+aiosqlite:////$(CURDIR)/data/xp-dev.db

.PHONY: help install migrate run-api run-worker run-bot run-web test lint backup-drill audit compose-up compose-down

help:
	@echo "install      - install python (uv) + node (bun) dependencies"
	@echo "migrate      - apply database migrations"
	@echo "run-api      - FastAPI on :8001"
	@echo "run-worker   - arq worker (needs XP_REDIS_URL)"
	@echo "backup-drill - backup and restore drill on a test copy"
	@echo "audit        - dependency audit"
	@echo "run-bot      - Telegram bot (needs XP_TELEGRAM_BOT_TOKEN)"
	@echo "run-web      - Nuxt Mini App on :3000"
	@echo "test / lint  - pytest / ruff"
	@echo "compose-up   - Postgres + Redis via infra/docker-compose.yml"

install:
	uv pip install --python $(PY) -e packages/py-core -e services/api -e services/worker \
	        -e services/telegram-adapter -e apps/bot
	bun install

migrate:
	cd services/api && XP_DATABASE_URL=$(API_URL) ../../$(VENV)/bin/alembic upgrade head

run-api:
	cd services/api && XP_DEV_MODE=$${XP_DEV_MODE:-true} XP_DATABASE_URL=$(API_URL) ../../$(VENV)/bin/uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload

run-worker:
	cd services/worker && ../../$(VENV)/bin/arq worker.settings.WorkerSettings

run-bot:
	cd apps/bot && ../../$(VENV)/bin/python -m bot.main

run-web:
	cd apps/web && bun run dev --port 3000

test:
	$(PY) -m pytest tests/ -q

lint:
	$(PY) -m ruff check packages services apps tests

backup-drill:
	$(PY) scripts/backup_drill.py

audit:
	$(PY) scripts/dependency_audit.py

compose-up:
	docker compose -f infra/docker-compose.yml up -d

compose-down:
	docker compose -f infra/docker-compose.yml down
