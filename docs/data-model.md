# Data model

[Documentation index](README.md) | [Architecture](architecture.md) | [Workflows](workflows.md)

## Inputs: the workbook

The checked-in [sample.xlsx](../data/sample.xlsx) has worksheets
`Year 2009-2010` and `Year 2010-2011`, with 5,000 data rows each (10,000 in
total). The [manifest](../tests/fixtures/MANIFEST.yaml) records the filename,
SHA-256, generation timestamp, and data-row count. The original
`data/online_retail_II.xlsx` is optional and ignored by Git.

The workbook headers and canonical names used by [config.py](../src/p01/config.py)
are:

| Workbook header | Canonical/raw field | Notes |
| --- | --- | --- |
| `Invoice` | `invoice_no` | `InvoiceNo` and `Invoice No` also map |
| `StockCode` | `stock_code` | `Stock Code` also maps |
| `Description` | Not mapped | Not stored in `raw_payload` |
| `Quantity` | `quantity` | Required |
| `InvoiceDate` | `invoice_ts_local` | `Invoice Date` also maps; must be an Excel datetime |
| `Price` | `unit_price` | `UnitPrice` and `Unit Price` also map |
| `Customer ID` | `customer_id` | Optional; `CustomerID` also maps |
| `Country` | `country` | Optional |

Header normalization strips surrounding whitespace, lowercases, and collapses
repeated whitespace. The loader looks for an invoice header before it starts
yielding rows; empty rows are skipped. It does not infer the timezone from
the country or translate source dates.

## Raw table: `raw.invoice_lines`

Defined in [data/schema.sql](../data/schema.sql) and written by
[load_raw.py](../src/p01/ingest/load_raw.py).

| Column | DuckDB type | Meaning |
| --- | --- | --- |
| `_ingest_id` | `UUID` | Generated per insert attempt; primary key |
| `_workbook_sha256` | `VARCHAR(64)` | SHA-256 of the workbook file |
| `_source_sheet` | `VARCHAR` | Worksheet title |
| `_source_row` | `INTEGER` | One-based Excel row number, including the header |
| `_ingested_at` | `TIMESTAMPTZ` | UTC timestamp generated once per ingestion call |
| `invoice_no` | `VARCHAR` | Invoice code; required |
| `stock_code` | `VARCHAR` | Stock/product code; required |
| `invoice_ts_local` | `TIMESTAMP` | Source wall time without timezone |
| `quantity` | `INTEGER` | Required; can be negative |
| `unit_price` | `DECIMAL(18,4)` | Required |
| `customer_id` | `VARCHAR` | Optional; integer-valued Excel floats become strings without `.0` |
| `country` | `VARCHAR` | Optional |
| `raw_payload` | `JSON` | Canonical mapped fields from that row, not every original column |

The insert statement uses `ON CONFLICT (_workbook_sha256, _source_sheet,
_source_row) DO NOTHING`. The unique key
`(_workbook_sha256, _source_sheet, _source_row)` makes an identical file and
row idempotent; it does not deduplicate invoice lines across different
workbooks or business keys. The code also creates indexes on `invoice_no` and
`invoice_ts_local`. Other constraint failures are not ignored.

## Staging view: `staging.stg_invoice_lines`

Defined in [stg_invoice_lines.sql](../dbt/models/staging/stg_invoice_lines.sql).
It passes through the raw columns except `raw_payload` and adds:

| Column | Definition |
| --- | --- |
| `line_amount` | `quantity * unit_price` |
| `is_cancellation` | `upper(invoice_no) like 'C%'` |
| `is_return` | `quantity < 0` |
| `is_debt_adjustment` | `upper(invoice_no) like 'A%'` |

These are independent flags. For example, a `C` invoice is marked as a
cancellation by prefix; `is_return` is determined by quantity, not by prefix.
Numeric invoice codes are not flagged by either prefix rule. The fixture
guarantees the numeric, `C`, and `A` types in each worksheet; it does not
guarantee every individual invoice code.

[staging/schema.yml](../dbt/models/staging/schema.yml) declares the raw source
and tests that `_ingest_id` is unique and non-null and `invoice_no` is
non-null. It is not a full data-quality or business-rule suite.

## Useful queries

Run these after ingestion and `dbt build`:

```sql
select _source_sheet, count(*) as rows
from raw.invoice_lines
group by _source_sheet
order by _source_sheet;

select
    count(*) as rows,
    count(*) filter (where is_cancellation) as cancellations,
    count(*) filter (where is_return) as returns,
    count(*) filter (where is_debt_adjustment) as debt_adjustments
from staging.stg_invoice_lines;
```

`stg_customers`, `stg_orders`, `int_customer_orders`, and marts are currently
empty placeholders. Do not rely on them for customer, order, or reporting
metrics yet.
