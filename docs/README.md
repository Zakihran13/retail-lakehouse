# Retail lakehouse documentation

This is a small Python/DuckDB project for loading Online Retail II invoice-line
data from Excel, preserving its source provenance, and building a dbt staging
view. Dagster provides an optional way to run ingestion from a UI or job.

## Where to start

| If you want to... | Read |
| --- | --- |
| Understand the overall design and what is implemented | [Architecture](architecture.md) |
| Run ingestion, dbt, tests, or Docker | [Workflows and commands](workflows.md) |
| Understand the raw table, staging view, and data semantics | [Data model](data-model.md) |
| Find out what a file or directory is for | [Repository map](repository-map.md) |
| Diagnose failures and understand configuration and persistence | [Operations and troubleshooting](operations.md) |

## The project in one minute

1. The checked-in [sample workbook](../data/sample.xlsx) contains 10,000 data
   rows across two worksheets. It is generated from an optional, locally
   supplied `data/online_retail_II.xlsx`.
2. The [fixture manifest](../tests/fixtures/MANIFEST.yaml) records the sample's
   SHA-256 and data-row count. The [shared checksum utility](../src/p01/utils/checksum.py)
   verifies the sample before ingestion opens DuckDB.
3. The [raw loader](../src/p01/ingest/load_raw.py) streams workbook rows,
   normalizes headers, records provenance, and writes to `raw.invoice_lines`.
4. The [Dagster job](../src/p01/definitions.py) calls that same loader. The job
   is manual; it does not run dbt.
5. The [dbt staging model](../dbt/models/staging/stg_invoice_lines.sql) reads
   the raw table and adds line amount, cancellation, return, and adjustment
   flags. Other model files are placeholders; no marts are implemented.

## What is and is not here

- **Implemented:** fixture sampling and manifest generation, checksum checks,
  raw Excel-to-DuckDB ingestion, a Dagster asset/job, and one dbt staging view
  with three data tests.
- **Placeholders:** download code, the `p01` console command, customer/order
  staging, intermediate customer-order logic, and marts.
- **Not wired together:** Dagster does not automatically invoke dbt; raw
  ingestion does not download the original workbook; the configured freshness
  and late-arrival settings are not used by the current pipeline.

The [root README](../README.md) is a short quick-start reference; this folder
is the longer guide for returning to the project later.
