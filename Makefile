.PHONY: setup run test smoke-test

setup:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Created .env file from .env.example file!"; \
	else \
		echo ".env file already exist!"; \
	fi


	uv sync --frozen
	docker build -t retail-lakehouse .
run:
	@set -a; \
		. ./.env; \
		mkdir -p "$$(dirname "$$P01_DUCKDB_PATH")"

	uv run python -m src.p01.ingest.load_raw \
		--source data/sample.xlsx \
		--db data/retail.duckdb

test:
	uv pip check
	uv run python -m pytest tests/smoke -v --tb=short

