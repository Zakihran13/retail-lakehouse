import argparse
import sys
from pathlib import Path
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from loguru import logger
import duckdb
from openpyxl import load_workbook

from p01.config import COLUMNS, MissingEnvironmentError, config
from p01.db.db_loader import insert_batch, load_schema, prepare_database
from p01.db.statement import INSERT
from p01.utils.checksum import (
    FIXTURE_GUIDANCE,
    FixtureChecksumError,
    manifest_checksum,
    verify_checksum,
)
from p01.utils.helper import norm
from p01.utils.helper import record


def load_manifest() -> str:
    return manifest_checksum(config.manifest_path)


def iter_source_rows(path: Path) -> Iterator[tuple[str, int, dict[str, Any]]]:
    logger.info(f"load the workbook at: {path}")
    workbook = load_workbook(path, read_only=True, data_only=True)

    try:
        for sheet in workbook.worksheets:
            logger.info(f"processing {path.name} on {sheet.title}")
            columns: dict[int, str] = {}  # index -> canonical name
            originals: dict[int, str] = {}  # index -> source header text

            for row_no, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                if not columns:
                    for index, cell in enumerate(row):
                        name = COLUMNS.get(norm(cell)) if cell is not None else None
                        if name is not None:
                            columns[index] = name
                            originals[index] = str(cell).strip()
                    continue
                if all(cell is None for cell in row):
                    continue
                yield sheet.title, row_no, {
                    columns[i]: row[i] if i < len(row) else None for i in columns
                }

    finally:
        workbook.close()


def load(source_path: Path, db_path: Path, batch_size: int = 5_000):
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    workbook_hash = load_manifest()

    logger.info("extracting workbook hash")
    verify_checksum(source_path, workbook_hash, config.manifest_path, FIXTURE_GUIDANCE)
    ingest_at = datetime.now(timezone.utc)
    logger.info(f"workbook hash extract: {workbook_hash}")
    logger.info("workbook hash is match! continuing the process...")

    logger.info(f"checking Database path at: {db_path}")
    database_existed = db_path.exists()
    prepare_database(db_path)
    logger.info("connecting to Database")
    con = duckdb.connect(str(db_path))

    try:
        logger.info("checking database schema")
        load_schema(con)

        batch_data: list[tuple[Any, ...]] = []
        for sheet, row_no, row in iter_source_rows(source_path):
            batch_data.append(record(sheet, row_no, row, workbook_hash, ingest_at))

            if len(batch_data) >= batch_size:
                insert_batch(con, batch_data, INSERT)
                batch_data.clear()

        if batch_data:
            insert_batch(con, batch_data, INSERT)

        data = con.execute("select * from raw.invoice_lines limit 10").df()
        print(data.to_string(index=False))

    finally:
        con.close()
        if not database_existed:
            db_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify and load the fixture into a temporary database.")
    parser.add_argument("--source", type=Path, help="Override the checked-in fixture path.")
    parser.add_argument("--db", type=Path, help="Override the temporary DuckDB path.")
    parser.add_argument(
        "--require-env", action="append", default=[], metavar="KEY",
        help="Require an environment variable; repeat for multiple keys (missing: exit 2).",
    )
    args = parser.parse_args(argv if argv is not None else [])
    try:
        config.require_env(*args.require_env)
        load(args.source or config.sample_data_path, args.db or config.temp_db_path)
    except MissingEnvironmentError as error:
        logger.error(str(error))
        return 2
    except FixtureChecksumError as error:
        logger.error(str(error))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
