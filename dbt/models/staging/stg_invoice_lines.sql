with source as (
    select * from {{ source('raw', 'invoice_lines') }}
)

select
    _ingest_id,
    _workbook_sha256,
    _source_sheet,
    _source_row,
    _ingested_at,
    invoice_no,
    stock_code,
    invoice_ts_local,
    quantity,
    unit_price,
    customer_id,
    country,
    quantity * unit_price as line_amount,
    upper(invoice_no) like 'C%' as is_cancellation,
    quantity < 0 as is_return,
    upper(invoice_no) like 'A%' as is_debt_adjustment
from source