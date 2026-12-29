"""Land every source row in raw.invoice_lines.

Scope: read rows, record where each came from, write once.
No dedupe, no timezone maths, no business keys - those are dbt's job.
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from loguru import logger

import duckdb
from openpyxl import load_workbook
from p01.config import COLUMNS, config
from p01.db.db_loader import MissingDatabaseError, load_schema, prepare_database
from p01.db.statement import INSERT
from p01.utils.checksum import (
    FIXTURE_GUIDANCE,
    ChecksumMismatchError,
    manifest_checksum,
    verify_checksum,
)
from p01.utils.helper import norm, text, required, local_ts
from p01.utils.helper import record, count_rows
from p01.db.function import load_data_10


def iter_source_rows(path: Path) -> Iterator[tuple[str, int, dict[str, Any]]]:
    logger.info(f"Reading File {path}")
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            logger.info(f"Iterating Worksheet: {sheet.title}")
            columns: dict[int, str] = {}  # index -> canonical name
            originals: dict[int, str] = {}  # index -> source header text

            for row_no, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                if not columns:
                    for index, cell in enumerate(row):
                        name = COLUMNS.get(norm(cell)) if cell is not None else None
                        if name is not None:
                            columns[index] = name
                            originals[index] = str(cell).strip()
                    if "invoice_no" not in columns.values():
                        columns.clear()
                        originals.clear()
                    continue
                if all(cell is None for cell in row):
                    continue
                yield sheet.title, row_no, {
                    columns[i]: row[i] if i < len(row) else None for i in columns
                }
    finally:
        workbook.close()


def load(
    source: Path,
    db_path: Path,
    batch_size: int = 5_000,
    expected_sha256: str | None = None,
    create_db: bool = True,
) -> tuple[int, int]:
    if expected_sha256 is not None:
        workbook_hash = verify_checksum(source, expected_sha256)
    elif source.name == config.sample_data_path.name:
        expected = manifest_checksum(config.manifest_path, source.name)
        workbook_hash = verify_checksum(source, expected, config.manifest_path, FIXTURE_GUIDANCE)
    else:
        workbook_hash = verify_checksum(source, config.workbook_sha or None, "P01_WORKBOOK_SHA256")

    logger.info(f"Checking Database at: {db_path}")
    prepare_database(db_path, create=create_db)

    ingested_at = datetime.now(timezone.utc)

    logger.info(f"Connecting db at: {db_path}")
    con = duckdb.connect(str(db_path))
    try:
        logger.info("Checking schema and total data!")
        load_schema(con)
        before = count_rows(con)

        batch: list[tuple[Any, ...]] = []
        for sheet, row_no, row in iter_source_rows(source):
            batch.append(record(sheet, row_no, row, workbook_hash, ingested_at))
            if len(batch) >= batch_size:
                con.executemany(INSERT, batch)
                batch.clear()

        if batch:
            con.executemany(INSERT, batch)

        # load 10 rows latest data
        data_10 = load_data_10(db_path)

        if not data_10.empty:
            logger.info(f"\n{data_10.to_string(index=False)}")

        return count_rows(con) - before, count_rows(con)
    except Exception:
        logger.exception("Failed to load raw invoice lines")
        raise
    finally:
        con.close()


def main() -> int:
    parser = argparse.ArgumentParser(prog="p01.ingest.load_raw")
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(os.environ.get("P01_SOURCE_PATH", "data/sample.xlsx")),
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(os.environ.get("P01_DUCKDB_PATH", "data/retail.duckdb")),
    )
    parser.add_argument("--expected-sha256", help="Expected SHA-256 for the source workbook.")
    database_creation = parser.add_mutually_exclusive_group()
    database_creation.add_argument(
        "--create-db", dest="create_db", action="store_true",
        help="Create a missing DuckDB database and parent directories (default).",
    )
    database_creation.add_argument(
        "--no-create-db", dest="create_db", action="store_false",
        help="Fail if the DuckDB database does not already exist.",
    )
    parser.set_defaults(create_db=True)
    args = parser.parse_args()

    logger.info("Starting Process!")
    try:
        inserted, total = load(
            args.source, args.db, expected_sha256=args.expected_sha256, create_db=args.create_db
        )
    except (ChecksumMismatchError, MissingDatabaseError) as error:
        logger.error(str(error))
        return 1
    print(f"inserted {inserted}, total {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
