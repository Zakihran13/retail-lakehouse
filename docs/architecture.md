# Architecture

[Documentation index](README.md) | [Workflows](workflows.md) | [Data model](data-model.md)

## System boundaries

```text
Optional original workbook: data/online_retail_II.xlsx
    |
    | data/sample.py (seeded, bounded sampling)
    v
Tracked fixture: data/sample.xlsx  <-- tests/fixtures/MANIFEST.yaml
    |
    | scripts/load_fixtures.py (fixture diagnostic)
    | p01.ingest.load_raw (production entry point; also called by Dagster)
    v
DuckDB: data/retail.duckdb
    raw.invoice_lines
    |
    | dbt build (separate command)
    v
DuckDB: staging.stg_invoice_lines
```

PostgreSQL is a separate Dagster metadata store. It is not the retail data
warehouse and is not used by the Python raw loader or dbt.

## Python application

- [config.py](../src/p01/config.py) defines `P01Config`, column aliases, and
  paths for the raw schema, fixture, manifest, and debug database.
- [load_raw.py](../src/p01/ingest/load_raw.py) is the main ingestion entry
  point. It computes or verifies a SHA-256, opens DuckDB, ensures `raw` exists,
  streams rows in batches, and returns `(inserted, total)`.
- [helper.py](../src/p01/utils/helper.py) converts values to the raw table's
  types and builds provenance; [statement.py](../src/p01/db/statement.py)
  contains the insert and preview SQL. The loader sends one bulk DuckDB
  statement per batch (5,000 rows by default), rather than one database call
  per row; the raw CLI exposes `--batch-size` for tuning. It ignores only
  conflicts on the workbook hash, sheet, and row, not unrelated constraints.
- [checksum.py](../src/p01/utils/checksum.py) holds the shared checksum
  exception and verification code. A mismatch stops ingestion before the
  database is opened.

## Dagster

[definitions.py](../src/p01/definitions.py) exposes:

| Dagster object | Meaning |
| --- | --- |
| `raw_invoice_lines` | Asset in group `retail`; calls `load_raw.load` |
| `ingest_retail` | Manual job selecting only `raw_invoice_lines` |
| `defs` | Exports the asset and job to the Dagster workspace |

Asset metadata reports `source`, `database`, `inserted`, and `total`.
The job has no schedule, no sensor, and no dbt dependency. Dagster uses
PostgreSQL for orchestration metadata; `raw.invoice_lines` is still in DuckDB.

## Docker composition

| Service | Role |
| --- | --- |
| `postgres` | PostgreSQL 16; Dagster metadata store |
| `webserver` | Dagster UI on localhost port 3000 by default |
| `user_code` | gRPC server exposing `p01.definitions` on port 4000 inside Compose |
| `daemon` | Dagster run coordination |
| `ingest` | Standalone ingestion command; opt-in `tools` profile |

The host `data/` directory is mounted at `/app/data` for all runtime services
that need it. The manifest is also copied into the images; if you regenerate
the tracked fixture and manifest, rebuild the images before relying on them.
Only the UI port is published to the host; PostgreSQL and the user-code gRPC
port are not. See [Operations](operations.md) for persistence and overrides.

## dbt

[dbt_project.yml](../dbt/dbt_project.yml) selects profile `p01_retail`.
[profiles.yml](../dbt/profiles.yml) uses the DuckDB adapter, target `dev`,
four threads, and the repository's `data/retail.duckdb` by default. The
[schema-name macro](../dbt/macros/generate_schema_name.sql) uses configured
schema names as-is, so the implemented view is `staging.stg_invoice_lines`,
not `main_staging.stg_invoice_lines`.

`dbt build` is a separate command. The only implemented dbt model is
`stg_invoice_lines`. The project declares staging views and marts tables, but
`stg_customers.sql`, `stg_orders.sql`, `int_customer_orders.sql`, and marts
are empty placeholders. The configuration currently emits a warning about
the unused marts configuration when dbt runs.

## Boundaries and design decisions

- The raw layer preserves workbook rows and provenance, not business-level
  deduplication. The exact same workbook hash, sheet, and row is ignored on
  repeat ingestion; a changed workbook has a different hash and can insert
  overlapping business lines again.
- The fixture is representative, not the full original dataset. It is capped
  across worksheets, with explicit invoice-code type coverage.
- Excel `Description` is not in the canonical column map and is not copied
  into `raw_payload`; if it is needed downstream, the ingestion mapping must
  change.
- The dbt staging view intentionally adds flags without converting or
  interpreting local invoice timestamps as UTC.
