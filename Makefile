.PHONY: up down test lint fmt bench index
up:
	docker compose up --build -d
down:
	docker compose down
test:
	uv run --all-packages --group dev pytest
lint:
	uv run --all-packages --group dev ruff check .
	uv run --all-packages --group dev mypy --explicit-package-bases sim/src api/app worker agent/app
fmt:
	uv run --all-packages --group dev ruff format .
bench:
	@echo "Benchmark is implemented in Phase 2."
index:
	@echo "Documentation indexing is implemented in Phase 3."
