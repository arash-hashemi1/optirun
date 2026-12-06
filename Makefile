.PHONY: up down test lint fmt bench index types
up:
	docker compose up --build -d
down:
	docker compose down
test:
	docker compose up -d --build --wait
	EMBEDDER=fake uv run --all-packages --group dev pytest
	npm --prefix web ci
	npm --prefix web test -- --run
lint:
	uv run --all-packages --group dev ruff check .
	uv run --all-packages --group dev mypy --explicit-package-bases sim/src api/app worker agent/app
	npm --prefix web ci
	npm --prefix web run lint
fmt:
	uv run --all-packages --group dev ruff format .
bench:
	uv run --all-packages --group dev python experiments/bench.py
index:
	docker compose up -d --wait postgres api
	uv run --package optirun-agent python -m agent.app.retrieval
types:
	uv run --package optirun-api python scripts/export_openapi.py web/openapi.json
	npm --prefix web run types
