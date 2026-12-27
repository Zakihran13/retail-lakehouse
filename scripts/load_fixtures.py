import hashlib
from pathlib import Path
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from loguru import logger
import duckdb
from openpyxl import load_workbook
import yaml

from p01.config import COLUMNS, config
from p01.db.db_loader import load_schema
from p01.db.statement import INSERT
from p01.utils.helper import norm
from p01.utils.helper import record


def load_manifest() -> dict:
    with config.manifest_path.open("r") as f:
        manifest_data = yaml.safe_load(f)

    return (
        manifest_data.get("datasets", {})
        .get("online_retail", {})
        .get("files", [])[-1]
        .get("hash")
    )


# load_manifest()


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

    except Exception as e:
        logger.error(f"error while iterating the workbook: {e}")

    finally:
        workbook.close()


def load(source_path: Path, db_path: Path, batch_size: int = 5_000):
    logger.info(f"checking Database path at: {db_path}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    workbook_hash = load_manifest()

    logger.info("extracting workbook hash")
    source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
    ingest_at = datetime.now(timezone.utc)
    logger.info(f"workbook hash extract: {source_hash}")

    logger.info("checksum workbook hash")
    if not (workbook_hash == source_hash):
        logger.warning("current workbook having incorrect hash. stopping the process")
        return
    logger.info("workbook hash is match! continuing the process...")

    logger.info("connecting to Database")
    con = duckdb.connect(str(db_path))

    try:
        logger.info("checking database schema")
        load_schema(con)

        batch_data: list[tuple[Any, ...]] = []
        for sheet, row_no, row in iter_source_rows(source_path):
            batch_data.append(record(sheet, row_no, row, workbook_hash, ingest_at))

            if len(batch_data) >= batch_size:
                con.executemany(INSERT, batch_data)
                batch_data.clear()

        if batch_data:
            con.executemany(INSERT, batch_data)

        data = con.execute("select * from raw.invoice_lines limit 10").df()
        print(data.to_string(index=False))

    except Exception as e:
        logger.error(f"found error: {e}")

    finally:
        con.close()
        db_path.unlink()


if __name__ == "__main__":
    raise SystemExit(load(config.sample_data_path, config.temp_db_path))
