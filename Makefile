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
	uv run python -m p01.ingest.load_raw \
		--require-env P01_DUCKDB_PATH

test:
	uv pip check
	uv run python -m pytest tests/smoke -v --tb=short

