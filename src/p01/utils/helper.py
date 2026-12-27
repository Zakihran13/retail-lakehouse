from __future__ import annotations

from datetime import datetime
from typing import Any
import json
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
import duckdb


def norm(value: object) -> str:
    return " ".join(str(value).strip().lower().split())


def text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # Excel gives 13085.0 for customer 13085
    return str(value).strip() or None


def required(row: dict[str, Any], key: str, where: str) -> Any:
    if row.get(key) is None:
        raise ValueError(f"{where}: missing required field {key!r}")
    return row[key]


def local_ts(value: object, where: str) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)  # keep wall time; UTC happens in dbt
    raise ValueError(f"{where}: expected a date, got {type(value).__name__}={value!r}")


def record(
    sheet: str,
    row_no: int,
    row: dict[str, Any],
    workbook_hash: str,
    ingested_at: datetime,
) -> tuple[Any, ...]:
    where = f"{sheet}!{row_no}"
    return (
        str(uuid.uuid4()),
        workbook_hash,
        sheet,
        row_no,
        ingested_at,
        text(required(row, "invoice_no", where)),
        text(required(row, "stock_code", where)),
        local_ts(required(row, "invoice_ts_local", where), where),
        int(required(row, "quantity", where)),
        Decimal(str(required(row, "unit_price", where))),
        text(row.get("customer_id")),
        text(row.get("country")),
        json.dumps(row, default=str),
    )


def count_rows(con: duckdb.DuckDBPyConnection) -> int:
    result = con.execute("select count(*) from raw.invoice_lines").fetchone()
    assert result is not None
    return int(result[0])
