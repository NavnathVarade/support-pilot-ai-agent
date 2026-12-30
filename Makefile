# Developer shortcuts. Python tooling is uv; Node tooling is npm.

.PHONY: setup testdbs db migrate seed api web test lint e2e eval up down
setup:
	cd backend && uv venv --python 3.12 .venv && VIRTUAL_ENV=$$PWD/.venv uv pip install -r requirements-dev.txt
	cd frontend && npm ci
db:
	docker run -d --name supportpilot-db -p 5432:5432 -e POSTGRES_USER=sp -e POSTGRES_PASSWORD=sp -e POSTGRES_DB=supportpilot pgvector/pgvector:pg16
testdbs:  ## extra databases used by pytest and the evaluation runner (the test suite wipes its schema)
	docker exec supportpilot-db psql -U sp -d postgres -c "CREATE DATABASE supportpilot_test" -c "CREATE DATABASE supportpilot_eval"
migrate:
	cd backend && uv run --no-sync alembic upgrade head
seed:
	cd backend && uv run --no-sync python -m app.cli seed
api:
	cd backend && uv run --no-sync uvicorn app.main:app --reload --port 8000
web:
	cd frontend && npm run dev
test:
	cd backend && uv run --no-sync pytest -q
	cd frontend && npm test
lint:
	cd backend && uv run --no-sync ruff check . && uv run --no-sync ruff format --check . && uv run --no-sync mypy app
	cd frontend && npm run lint && npm run typecheck
e2e:
	cd frontend && npm run e2e
eval:
	cd backend && uv run --no-sync python -m eval.run_eval
up:
	docker compose up --build -d
down:
	docker compose down
