import errno
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb
from loguru import logger

from p01.config import config
from p01.db.statement import INSERT


class MissingDatabaseError(FileNotFoundError):
    def __init__(self, path: Path):
        super().__init__(
            errno.ENOENT,
            "DuckDB database does not exist; pass create_db=True or use --create-db to initialize it",
            str(path),
        )


def prepare_database(path: Path, create: bool = True) -> None:
    if path.exists():
        if not path.is_file():
            raise IsADirectoryError(errno.EISDIR, "DuckDB database path is not a file", str(path))
        return
    if not create:
        raise MissingDatabaseError(path)

    parent = path.parent
    if not parent.exists():
        logger.warning(f"DuckDB parent directory does not exist at {parent}; creating it for {path}")
        parent.mkdir(parents=True, exist_ok=True)
    elif not parent.is_dir():
        raise NotADirectoryError(errno.ENOTDIR, "DuckDB parent path is not a directory", str(parent))
    logger.warning(f"DuckDB database does not exist at {path}; creating a new database")


def load_schema(client, schema_path: str = config.schema_path):
    with open(schema_path, "r") as f:
        schema = f.read()

    return client.execute(schema)


def insert_batch(
    client: duckdb.DuckDBPyConnection,
    rows: Sequence[tuple[Any, ...]],
    statement: str = INSERT,
) -> None:
    if not rows:
        return
    if len(rows[0]) != 13:
        raise ValueError("Raw invoice rows must contain 13 columns")
    columns = [list(column) for column in zip(*rows, strict=True)]
    client.execute(statement, columns)

