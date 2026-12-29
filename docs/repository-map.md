# Repository map

[Documentation index](README.md) | [Architecture](architecture.md) | [Workflows](workflows.md)

Paths below are relative to the repository root. An empty file is explicitly
called out; it is not an undocumented feature.

## Root

| Path | Purpose |
| --- | --- |
| [README.md](../README.md) | Short quick start and link to these docs |
| [pyproject.toml](../pyproject.toml) | Python project metadata, dependencies, Python floor, `p01` console entry point |
| [uv.lock](../uv.lock) | Locked dependency versions for `uv sync --frozen` |
| [.python-version](../.python-version) | Python 3.12 selection for uv |
| [.env.example](../.env.example) | Example environment variables; `.env` itself is ignored |
| [Makefile](../Makefile) | `setup`, `run`, and smoke-test shortcuts |
| [compose.yml](../compose.yml) | PostgreSQL, Dagster webserver/user-code/daemon, and standalone ingestion |
| [Dockerfile](../Dockerfile) | Multi-stage standalone ingestion image |
| [.dockerignore](../.dockerignore) | Excludes Git, virtual environments, local databases, and the original workbook from Docker context |
| [.gitignore](../.gitignore) | Excludes local `.env`, databases, dbt outputs, and the original workbook |
| [.vscode/launch.json](../.vscode/launch.json) | VS Code debug configuration for running the current Python file with prompted arguments |
| [docs/](README.md) | This guide |

## `src/p01/`: application

| Path | Purpose |
| --- | --- |
| [src/__init__.py](../src/__init__.py) | Empty package marker |
| [src/p01/__init__.py](../src/p01/__init__.py) | `main()` prints a greeting; the `p01` console entry point is a placeholder |
| [src/p01/config.py](../src/p01/config.py) | Settings, column aliases, and default project paths |
| [src/p01/definitions.py](../src/p01/definitions.py) | `raw_invoice_lines` asset, `ingest_retail` job, and Dagster definitions |
| [src/p01/ingest/load_raw.py](../src/p01/ingest/load_raw.py) | Main workbook-to-DuckDB ingestion and CLI |
| [src/p01/ingest/download.py](../src/p01/ingest/download.py) | Empty; no download implementation |
| [src/p01/ingest/__init__.py](../src/p01/ingest/__init__.py) | Empty package marker |
| [src/p01/db/db_loader.py](../src/p01/db/db_loader.py) | Executes `data/schema.sql` |
| [src/p01/db/statement.py](../src/p01/db/statement.py) | Raw insert and preview SQL |
| [src/p01/db/function.py](../src/p01/db/function.py) | Fetches up to ten raw rows into pandas |
| [src/p01/utils/helper.py](../src/p01/utils/helper.py) | Header normalization, value conversion, provenance/row mapping, and row count |
| [src/p01/utils/checksum.py](../src/p01/utils/checksum.py) | Manifest lookup, SHA-256 verification, and shared mismatch exception |
| [src/p01/main.py](../src/p01/main.py) | Empty; separate from `src/p01/__init__.py` and not the ingestion entry point |

## `data/` and `scripts/`: fixtures

| Path | Purpose |
| --- | --- |
| [data/sample.py](../data/sample.py) | Two-pass, seeded sampler; caps data across all worksheets and reserves invoice-code types |
| [data/sample.xlsx](../data/sample.xlsx) | Tracked 10,000-row fixture, split across two sheets |
| [data/schema.sql](../data/schema.sql) | Defines `raw.invoice_lines`, unique key, and indexes |
| [data/__init__.py](../data/__init__.py) | Empty package marker |
| [scripts/sample_fixtures.py](../scripts/sample_fixtures.py) | Computes fixture SHA-256 and row count; updates manifest |
| [scripts/load_fixtures.py](../scripts/load_fixtures.py) | Verifies and loads fixture into a temporary database; prints preview |
| [tests/fixtures/MANIFEST.yaml](../tests/fixtures/MANIFEST.yaml) | Tracked fixture filename, hash, generation timestamp, and row count |
| `data/online_retail_II.xlsx` | Optional original workbook; ignored by Git and Docker |
| `data/retail.duckdb` | Default local DuckDB database; ignored by Git |
| `data/debug/` | Temporary fixture database location; DuckDB files here are ignored by Git |

## `dbt/`: transformations

| Path | Purpose |
| --- | --- |
| [dbt/dbt_project.yml](../dbt/dbt_project.yml) | dbt project name, profile, staging view and marts table configuration |
| [dbt/profiles.yml](../dbt/profiles.yml) | DuckDB profile; default path is repository `data/retail.duckdb` |
| [dbt/macros/generate_schema_name.sql](../dbt/macros/generate_schema_name.sql) | Uses custom schema names as-is (e.g. `staging`) |
| [dbt/models/staging/stg_invoice_lines.sql](../dbt/models/staging/stg_invoice_lines.sql) | The one implemented model; adds amount and invoice flags |
| [dbt/models/staging/schema.yml](../dbt/models/staging/schema.yml) | Declares raw source and three data tests |
| [dbt/models/staging/stg_customers.sql](../dbt/models/staging/stg_customers.sql) | Empty placeholder |
| [dbt/models/staging/stg_orders.sql](../dbt/models/staging/stg_orders.sql) | Empty placeholder |
| [dbt/models/intermediate/int_customer_orders.sql](../dbt/models/intermediate/int_customer_orders.sql) | Empty placeholder |
| [dbt/models/marts/schema.yml](../dbt/models/marts/schema.yml) | Empty placeholder; no mart SQL is implemented |
| [dbt/.user.yml](../dbt/.user.yml) | dbt user configuration; excluded from the Docker build context |
| `dbt/target/`, `dbt/logs/` | Generated dbt output; ignored by Git |

## `docker/` and `tests/`

| Path | Purpose |
| --- | --- |
| [docker/Dockerfile.dagster](../docker/Dockerfile.dagster) | Dagster webserver and daemon image |
| [docker/Dockerfile.user_code](../docker/Dockerfile.user_code) | Dagster user-code gRPC image |
| [docker/dagster.yaml](../docker/dagster.yaml) | Dagster PostgreSQL storage, queued coordinator, and local artifact/log paths |
| [docker/workspace.yaml](../docker/workspace.yaml) | gRPC workspace pointing to `user_code:4000` |
| [tests/test_sample.py](../tests/test_sample.py) | Sampling limits, type coverage, determinism, manifest hash/row count |
| [tests/test_load_fixtures.py](../tests/test_load_fixtures.py) | Shared checksum behavior, fixture and raw loader, mismatch handling |
| [tests/smoke/test_config.py](../tests/smoke/test_config.py) | `.env` loading and environment precedence |
| [tests/smoke/test_ingestion.py](../tests/smoke/test_ingestion.py) | Basic project paths and sample ingestion |
| [tests/smoke/test_dagster.py](../tests/smoke/test_dagster.py) | Asset/job exposure, idempotence, and failures |
| [tests/smoke/test_dbt_profile.py](../tests/smoke/test_dbt_profile.py) | dbt database resolution from root and dbt directory, plus override |
| [tests/smoke/__init__.py](../tests/smoke/__init__.py) | Empty package marker |
