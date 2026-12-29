# Workflows and commands

[Documentation index](README.md) | [Operations](operations.md) | [Repository map](repository-map.md)

Run commands from the repository root unless noted otherwise. The project
requires Python 3.12 or newer; `.python-version` selects 3.12. Docker Compose
is optional for local Python and dbt work.

## Set up locally

```bash
uv sync --frozen
```

If you need a local environment file, start from [.env.example](../.env.example):

```bash
cp .env.example .env
```

The repository ignores `.env`. For a custom workbook, either pass
`--expected-sha256` or set `P01_WORKBOOK_SHA256` to its known hash; the example
pin is for a different non-fixture workbook and should not be assumed to
match your file. The checked-in sample uses the fixture manifest instead.

## Ingest the checked-in fixture

```bash
uv run python -m p01.ingest.load_raw \
  --source data/sample.xlsx \
  --db data/retail.duckdb
```

The command reports `inserted N, total M`. Repeating it for an unchanged
workbook is safe: the same workbook hash, sheet, and row are ignored on
subsequent runs. The loader also prints a preview of up to ten raw rows.
Run ingestion before dbt so `raw.invoice_lines` exists.
Use `--batch-size 5000` (the default) to tune the number of rows sent in one
DuckDB insert; it must be at least 1.

If the database is missing, ingestion logs a warning and creates it, along
with missing parent directories. To require an existing database instead:

```bash
uv run python -m p01.ingest.load_raw \
  --source data/sample.xlsx --db data/retail.duckdb --no-create-db
```

`--create-db` explicitly selects the default behavior. Strict mode exits with
status `1` before creating a file or parent directories when the database is
missing.

To exercise the fixture-specific debug script instead:

```bash
uv run python scripts/load_fixtures.py
```

It checks the fixture manifest, writes to `data/debug/temp_db.duckdb`,
prints a preview, and deletes that database if it did not exist beforehand.
An existing database at that path is preserved. This script is not a
substitute for populating `data/retail.duckdb`.

## Ingest another workbook

```bash
uv run python -m p01.ingest.load_raw \
  --source path/to/workbook.xlsx \
  --db data/retail.duckdb \
  --expected-sha256 YOUR_EXPECTED_SHA256
```

The explicit checksum takes precedence. For non-fixture workbooks with no
explicit checksum, `P01_WORKBOOK_SHA256` is used if set; otherwise the source
is accepted and its computed hash is still recorded. The source must have
the mapped headers and required fields described in the [data model](data-model.md).

## Run Dagster

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f webserver user_code daemon
```

Open <http://localhost:3000>, select `ingest_retail`, and launch a run.
No schedule or sensor is configured. The job invokes the same raw loader;
it does not invoke dbt.

For standalone Docker ingestion:

```bash
docker compose run --build --rm ingest
```

Or build and run the standalone image directly:

```bash
docker build -t retail-lakehouse .
docker run --rm -v "$PWD/data:/app/data" retail-lakehouse
```

`RETAIL_SOURCE_PATH` overrides the Compose source; `RETAIL_DUCKDB_PATH`
overrides the Compose DuckDB destination. The standalone image can receive
`P01_SOURCE_PATH` and `P01_DUCKDB_PATH` directly. Rebuild the images after
regenerating the checked-in fixture and manifest.

## Build and test dbt

From the repository root:

```bash
uv run dbt debug --project-dir dbt --profiles-dir dbt
uv run dbt build --project-dir dbt --profiles-dir dbt
```

Or from the dbt directory:

```bash
cd dbt
uv run dbt debug
uv run dbt build
```

Both use `data/retail.duckdb` by default. The current build materializes
`staging.stg_invoice_lines` and runs the three tests in staging's schema
configuration. The project currently warns that the marts configuration
has no resources. Set `DBT_DUCKDB_PATH` to override the database; a relative
override is interpreted from the current working directory.

## Regenerate the fixture

Place the original `online_retail_II.xlsx` at `data/online_retail_II.xlsx`.
It is ignored by Git and there is no implemented download command.

```bash
uv run python data/sample.py
uv run python scripts/sample_fixtures.py
```

The first command writes `data/sample.xlsx`; the second computes its SHA-256
and nonempty data-row count and replaces the latest manifest entry. The
sampler defaults to 10,000 data rows across all sheets, seed `42`, and
reserves each invoice-code type present in each sheet when the limit permits.
If the limit cannot fit all workbook-wide types, generation raises an error.
It preserves worksheet headers and source row order; headers and empty rows
are not counted as data.

## Run tests

```bash
uv run python -m pytest tests -q
uv run python -m pytest tests/smoke -v
uv pip check
```

The full suite includes fixture sampling, checksum errors and precedence,
raw ingestion, Dagster materialization, configuration, and dbt profile
resolution. Some smoke tests use the checked-in sample and temporary
databases; no running PostgreSQL or Docker service is required for them.

## Make shortcuts

| Command | What it does |
| --- | --- |
| `make setup` | Copies `.env.example` if needed, syncs dependencies, builds the standalone image |
| `make run` | Sources `.env`, creates the configured DuckDB parent if needed, then runs ingestion with hard-coded `data/sample.xlsx` and `data/retail.duckdb` paths |
| `make test` | Runs `uv pip check` and smoke tests, not the full test suite |

`make run` requires `P01_DUCKDB_PATH` in `.env` or the process environment.
It uses `P01_SOURCE_PATH` when set and otherwise the checked-in fixture.
The example environment defaults to `data/retail.duckdb` relative to the
repository root; the containers use `/app/data/retail.duckdb` explicitly.
