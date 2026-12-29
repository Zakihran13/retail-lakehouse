INSERT = """
    insert into raw.invoice_lines (
        _ingest_id, _workbook_sha256, _source_sheet, _source_row, _ingested_at,
        invoice_no, stock_code, invoice_ts_local, quantity, unit_price,
        customer_id, country, raw_payload
    )
    select
        unnest(?::varchar[])::uuid,
        unnest(?::varchar[]),
        unnest(?::varchar[]),
        unnest(?::integer[]),
        unnest(?::timestamptz[]),
        unnest(?::varchar[]),
        unnest(?::varchar[]),
        unnest(?::timestamp[]),
        unnest(?::integer[]),
        unnest(?::decimal(18,4)[]),
        unnest(?::varchar[]),
        unnest(?::varchar[]),
        unnest(?::varchar[])::json
    on conflict (_workbook_sha256, _source_sheet, _source_row) do nothing;
"""


LOAD_DATA_10 = """
    select * from raw.invoice_lines
    order by _ingest_id desc
    limit 10;
"""