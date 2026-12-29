from __future__ import annotations

from datetime import datetime
from typing import Any
import json
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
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


def required_text(value: object, key: str, where: str) -> str:
    result = text(value)
    if result is None:
        raise ValueError(f"{where}: missing required field {key!r}")
    return result


def integer_field(value: object, key: str, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ValueError(f"{where}: invalid {key} {value!r}; expected an integer")
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{where}: invalid {key} {value!r}; expected an integer") from error
    if isinstance(value, (float, Decimal)) and value != result:
        raise ValueError(f"{where}: invalid {key} {value!r}; expected an integer")
    return result


def decimal_field(value: object, key: str, where: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{where}: invalid {key} {value!r}; expected a decimal number") from error
    if not result.is_finite():
        raise ValueError(f"{where}: invalid {key} {value!r}; expected a finite decimal number")
    return result


def local_ts(value: object, where: str) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)  # keep wall time; UTC happens in dbt
    raise ValueError(
        f"{where}: invalid invoice_ts_local {value!r}; expected a date, got {type(value).__name__}"
    )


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
        required_text(required(row, "invoice_no", where), "invoice_no", where),
        required_text(required(row, "stock_code", where), "stock_code", where),
        local_ts(required(row, "invoice_ts_local", where), where),
        integer_field(required(row, "quantity", where), "quantity", where),
        decimal_field(required(row, "unit_price", where), "unit_price", where),
        text(row.get("customer_id")),
        text(row.get("country")),
        json.dumps(row, default=str),
    )


def count_rows(con: duckdb.DuckDBPyConnection) -> int:
    result = con.execute("select count(*) from raw.invoice_lines").fetchone()
    assert result is not None
    return int(result[0])
