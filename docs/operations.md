# Operations and troubleshooting

[Documentation index](README.md) | [Workflows](workflows.md) | [Architecture](architecture.md)

## Configuration

[P01Config](../src/p01/config.py) uses Pydantic settings and reads `.env`.
Environment variables take precedence. The raw CLI also reads
`P01_SOURCE_PATH` and `P01_DUCKDB_PATH` directly for its defaults; passing
`--source` or `--db` is the clearest way to override them for a single run.

| Variable | Current behavior |
| --- | --- |
| `P01_SOURCE_PATH` | Dagster and raw CLI source override; default is the checked-in fixture |
| `P01_DUCKDB_PATH` | Dagster and raw CLI database override; fallback is `data/retail.duckdb`; required by `make run` |
| `P01_WORKBOOK_SHA256` | Expected checksum for non-fixture workbooks; raw CLI `--expected-sha256` takes precedence |
| `P01_SOURCE_SHA256` | Described as a ZIP pin; download implementation is empty, so this is not currently checked |
| `P01_SOURCE_URL` | Configured upstream URL; download implementation is empty |
| `P01_AS_OF_DATE`, `P01_LATE_LOOKBACK_DAYS`, `P01_MAX_LATE_RATIO` | Declared settings; no current ingestion/dbt implementation consumes them |
| `P01_DUCKDB_THREADS`, `P01_LOG_LEVEL` | Declared settings; not applied by the raw loader or dbt profile |
| `P01_DAGSTER_HOME` | Declared setting; Compose sets `DAGSTER_HOME` separately for the Dagster containers |
| `RETAIL_SOURCE_PATH`, `RETAIL_DUCKDB_PATH` | Compose substitutions passed as `P01_SOURCE_PATH` and `P01_DUCKDB_PATH` |
| `DAGSTER_PORT` | Compose UI host port, default `3000` |
| `DAGSTER_POSTGRES_PASSWORD` | Compose PostgreSQL password, default `dagster`; set a unique password before first startup |
| `DBT_DUCKDB_PATH` | dbt profile override; relative paths are resolved from the current working directory |

The Compose environment maps path overrides and Dagster/PostgreSQL settings;
it does not forward `P01_WORKBOOK_SHA256` from the host by default. To verify
a custom workbook in Compose, provide that value explicitly to the relevant
service environment or run the standalone image with `-e P01_WORKBOOK_SHA256=...`.
The checked-in `sample.xlsx` always uses its manifest unless an explicit
raw-loader checksum is provided.

The fixture script needs no environment variables by default: it uses fixed
project paths. For environments that require configuration, use repeatable
`--require-env KEY` checks on the fixture script or raw ingestion CLI. Known
`P01_*` settings may come from the process
environment or `.env`; other keys are read from the process environment.
Missing or blank values are reported by name and exit with status `2` before
the database is opened. `make run` always requires `P01_DUCKDB_PATH`. For example:

```bash
uv run python scripts/load_fixtures.py --require-env P01_SOURCE_PATH --require-env P01_DUCKDB_PATH
```

These checks do not change the fixture script's default paths. To use those
values as overrides, pass `--source` and `--db` explicitly, for example
`--source "$P01_SOURCE_PATH" --db "$P01_DUCKDB_PATH"` after the checks.

## Persistence and cleanup

- `data/` is a bind mount in Compose. `data/retail.duckdb` remains on the host
  when containers stop; it is ignored by Git.
- `postgres_data` stores Dagster metadata. `dagster_home` stores Dagster
  artifacts and local compute logs. These are named Docker volumes.
- `docker compose down` retains both named volumes and host data.
- `docker compose down -v` deletes named volumes, including Dagster metadata
  and logs; it does not delete the host `data/` bind mount. Treat it as a
  destructive reset, not a routine stop command.
- Changing `DAGSTER_POSTGRES_PASSWORD` does not change an existing PostgreSQL
  volume's password. For a fresh local environment, set a unique password
  before first startup.

## Common failures

### Workbook checksum mismatch

The shared error reports the workbook path, expected hash, actual hash, and
the checksum source. The raw CLI exits with status `1` before opening DuckDB;
Dagster propagates the error as an asset failure.

1. If the change was intentional, regenerate the fixture manifest with
   `uv run python scripts/sample_fixtures.py`. For an external workbook,
   update `P01_WORKBOOK_SHA256` or the explicit `--expected-sha256`.
2. If the change was not intentional, restore the known workbook or
   investigate what changed.
3. Rebuild Docker images after changing the tracked sample or manifest:
   `docker compose up --build -d` (or `docker compose run --build --rm ingest`
   for standalone ingestion).

The checksum is not a security signature; it is an integrity check against
the value you chose to trust.

### Raw ingestion reports a row or database error

Raw ingestion identifies the operation and workbook in failures. Row errors
also report the worksheet and one-based Excel row (for example, `Year
2009-2010!2`), the field, and the invalid value when available. Database
errors identify the DuckDB path and whether initialization, connection, or a
batch insert failed. The CLI exits with status `1`; the underlying exception
is preserved for callers and Dagster. If a batch has already been written,
the failure does not undo those earlier batches; rerunning after correcting
the input skips previously inserted workbook/sheet/row combinations.

### dbt cannot find `raw.invoice_lines`

Run raw ingestion first into the database dbt is using:

```bash
uv run python -m p01.ingest.load_raw --source data/sample.xlsx --db data/retail.duckdb
uv run dbt build --project-dir dbt --profiles-dir dbt
```

If you use `DBT_DUCKDB_PATH`, make sure ingestion uses that same file.
`dbt debug` tests the connection, not whether raw data was ingested.

### dbt path failed when run from `dbt/`

The profile derives its default from the profile directory, so it points to
the repository's `data/retail.duckdb` whether invoked from the root with
`--project-dir dbt --profiles-dir dbt` or from inside `dbt/`. If it still
fails, check `DBT_DUCKDB_PATH` and ensure the parent directory exists.

### DuckDB is locked or unavailable

DuckDB is a single-file database. Avoid simultaneous writers and keep
interactive connections closed before starting another process. For a
read-only inspection, open the database with `read_only=True` if another
process is not holding an incompatible lock.

Raw ingestion warns when it creates a missing database or parent directory.
Use `--no-create-db` to fail explicitly when the database does not exist
instead of silently initializing a new one. The CLI exits with status `1`
and does not create the database or parent directories in strict mode.

### The Dagster UI cannot reach user code

Check `docker compose ps` and
`docker compose logs -f webserver user_code daemon`. The workspace expects
`user_code:4000`, and the user-code server must start before the webserver
is healthy. PostgreSQL must also become healthy.

### Which project command runs ingestion?

`uv run p01` and `uv run python -m p01.ingest.load_raw` run the same
ingestion CLI. `scripts/load_fixtures.py` is a separate debug workflow and
does not populate the default retail database.
