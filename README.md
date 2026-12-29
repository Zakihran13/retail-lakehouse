# Retail lakehouse

For the project guide, architecture, data model, and troubleshooting, start at
the [documentation index](docs/README.md).

## Run with Docker Compose

Build and start the Dagster webserver, user-code server, daemon and PostgreSQL:

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f webserver user_code daemon
```

Open <http://localhost:3000>, select **ingest_retail** and launch a run to load
`data/sample.xlsx` into `data/retail.duckdb`. The job is manual; no schedule is
configured. PostgreSQL stores Dagster metadata, while DuckDB holds retail data.
The `data` directory is bind-mounted so DuckDB persists on the host; the
`postgres_data` and `dagster_home` named volumes store Dagster state. The
webserver, daemon and user-code server all use the same Python 3.12 project
environment; the daemon coordinates queued runs and the user-code server
starts run workers using that environment.

To run ingestion directly without Dagster:

```bash
docker compose run --build --rm ingest
```

The standalone image can also be built and run directly:

```bash
docker build -t retail-lakehouse .
docker run --rm -v "$PWD/data:/app/data" retail-lakehouse
```

To use another workbook, set `RETAIL_SOURCE_PATH` for Compose or
`P01_SOURCE_PATH` in the standalone image's environment (or pass
`--source /app/data/your.xlsx` to the standalone ingestion command). The
default Compose path is `/app/data/sample.xlsx`; `RETAIL_DUCKDB_PATH` overrides
the Compose database path. The PostgreSQL port is not published; the UI binds
to localhost. `DAGSTER_PORT` changes the local UI port and
`DAGSTER_POSTGRES_PASSWORD` changes the local development database password.
Set a unique password before first startup; changing it afterward does not
change an existing PostgreSQL volume's password. `docker compose down` retains
the data; `docker compose down -v` deletes the named volumes, including Dagster
metadata.

For local Python development:

```bash
uv sync --frozen
uv run p01 --source data/sample.xlsx --db data/retail.duckdb
# Equivalent module invocation:
uv run python -m p01.ingest.load_raw --source data/sample.xlsx --db data/retail.duckdb
uv run python -m pytest tests/smoke -v
```

`make setup && make run` creates `.env` from the example if needed and runs
ingestion with `P01_DUCKDB_PATH` (default `data/retail.duckdb`). The Make
target requires that key and exits with status `2` when it is missing or blank.

To build and test the dbt models from either directory:

```bash
cd dbt && uv run dbt build
# Or, from the repository root:
uv run dbt build --project-dir dbt --profiles-dir dbt
```

Both use the repository's `data/retail.duckdb`. Set `DBT_DUCKDB_PATH` to
override the database path; relative overrides are resolved from the current
working directory.

To regenerate the checked-in sample fixture from `data/online_retail_II.xlsx`:

```bash
uv run python data/sample.py
uv run python scripts/sample_fixtures.py
```

Sampling defaults to 10,000 data rows across all worksheets (headers do not
count), using a fixed seed. It preserves all invoice-code types found in the
source: numeric invoices, `C` cancellations, `A` debt adjustments, and any other
letter prefixes. When the limit permits, each type is represented in every
worksheet where it occurs; a limit too small for all workbook-wide types raises
an error. The manifest records the resulting hash and data-row count.

`uv run python scripts/load_fixtures.py` verifies the fixture against that
manifest before opening the database. A checksum mismatch exits with status 1
and reports both hashes without loading data. If the fixture changed
intentionally, rerun `uv run python scripts/sample_fixtures.py` to update the
manifest; otherwise restore the fixture or investigate the change.

Raw ingestion uses the same checksum check for `sample.xlsx`. For other
workbooks, set `P01_WORKBOOK_SHA256` or pass `--expected-sha256` to
`uv run python -m p01.ingest.load_raw`; an explicit checksum takes precedence.
Other workbooks without a configured checksum are still accepted, and their
computed SHA-256 is recorded with each row. The manifest is also copied into
the Docker images so the default fixture is checked there.