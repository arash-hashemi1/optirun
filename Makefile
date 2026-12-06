.PHONY: up down test lint fmt bench index
up:
	docker compose up --build -d
down:
	docker compose down
test:
	docker compose up -d --wait postgres redis azurite
	uv run --all-packages --group dev pytest
lint:
	uv run --all-packages --group dev ruff check .
	uv run --all-packages --group dev mypy --explicit-package-bases sim/src api/app worker agent/app
fmt:
	uv run --all-packages --group dev ruff format .
bench:
	uv run --all-packages --group dev python experiments/bench.py
index:
	@echo "Documentation indexing is implemented in Phase 3."
