"""Land every source row in raw.invoice_lines.

Scope: read rows, record where each came from, write once.
No dedupe, no timezone maths, no business keys - those are dbt's job.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import uuid
from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zipfile import BadZipFile
from loguru import logger

import duckdb
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from p01.config import COLUMNS, MissingEnvironmentError, config
from p01.db.db_loader import MissingDatabaseError, insert_batch, load_schema, prepare_database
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


class IngestionError(RuntimeError):
    def __init__(
        self, stage: str, source: Path, database: Path | None, cause: Exception,
        sheet: str | None = None, row_no: int | None = None,
    ):
        self.stage = stage
        self.source = source
        self.database = database
        self.sheet = sheet
        self.row_no = row_no
        location = f", {sheet}!{row_no}" if sheet is not None and row_no is not None else ""
        database_info = f", database {database}" if database is not None else ""
        super().__init__(
            f"Raw ingestion failed while {stage} (workbook {source}{database_info}{location}): "
            f"{type(cause).__name__}: {cause}"
        )


class RowValidationError(IngestionError, ValueError):
    pass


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
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if not source.exists():
        raise FileNotFoundError(errno.ENOENT, "Workbook not found; check --source or P01_SOURCE_PATH", str(source))

    try:
        if expected_sha256 is not None:
            workbook_hash = verify_checksum(source, expected_sha256)
        elif source.name == config.sample_data_path.name:
            expected = manifest_checksum(config.manifest_path, source.name)
            workbook_hash = verify_checksum(source, expected, config.manifest_path, FIXTURE_GUIDANCE)
        else:
            workbook_hash = verify_checksum(source, config.workbook_sha or None, "P01_WORKBOOK_SHA256")
    except (ChecksumMismatchError, FileNotFoundError):
        raise
    except (OSError, ValueError) as error:
        raise IngestionError("verifying the workbook checksum", source, db_path, error) from error

    logger.info(f"Checking Database at: {db_path}")
    try:
        prepare_database(db_path, create=create_db)
    except MissingDatabaseError:
        raise
    except OSError as error:
        raise IngestionError("preparing the DuckDB database", source, db_path, error) from error

    ingested_at = datetime.now(timezone.utc)

    logger.info(f"Connecting db at: {db_path}")
    try:
        con = duckdb.connect(str(db_path))
    except (duckdb.Error, OSError) as error:
        raise IngestionError("connecting to DuckDB", source, db_path, error) from error

    stage = "initializing the raw schema and counting existing rows"
    try:
        logger.info("Checking schema and total data!")
        load_schema(con)
        before = count_rows(con)

        batch: list[tuple[Any, ...]] = []
        last_location = ""
        stage = "reading the workbook"
        for sheet, row_no, row in iter_source_rows(source):
            last_location = f"{sheet}!{row_no}"
            try:
                batch.append(record(sheet, row_no, row, workbook_hash, ingested_at))
            except (ValueError, TypeError, ArithmeticError) as error:
                raise RowValidationError(
                    "validating a worksheet row", source, db_path, error, sheet, row_no
                ) from error

            if len(batch) >= batch_size:
                stage = f"inserting a batch of {len(batch)} rows ending at {last_location}"
                insert_batch(con, batch, INSERT)
                batch.clear()
            stage = "reading the workbook"

        if batch:
            stage = f"inserting a batch of {len(batch)} rows ending at {last_location}"
            insert_batch(con, batch, INSERT)

        # load 10 rows latest data
        stage = "fetching the raw preview"
        data_10 = load_data_10(db_path)

        if not data_10.empty:
            logger.info(f"\n{data_10.to_string(index=False)}")

        stage = "counting raw invoice lines after ingestion"
        return count_rows(con) - before, count_rows(con)
    except IngestionError:
        raise
    except (duckdb.Error, OSError, ValueError, TypeError, KeyError, BadZipFile, InvalidFileException, SyntaxError) as error:
        raise IngestionError(stage, source, db_path, error) from error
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
    parser.add_argument("--batch-size", type=int, default=5_000, help="Rows per DuckDB insert (default: 5000).")
    parser.add_argument(
        "--require-env", action="append", default=[], metavar="KEY",
        help="Require an environment variable; repeat for multiple keys (missing: exit 2).",
    )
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
    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")

    logger.info("Starting Process!")
    try:
        config.require_env(*args.require_env)
        inserted, total = load(
            args.source, args.db, batch_size=args.batch_size,
            expected_sha256=args.expected_sha256, create_db=args.create_db,
        )
    except MissingEnvironmentError as error:
        logger.error(str(error))
        return 2
    except (ChecksumMismatchError, MissingDatabaseError, IngestionError, FileNotFoundError) as error:
        logger.error(str(error))
        return 1
    print(f"inserted {inserted}, total {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
