import hashlib
import yaml
from pathlib import Path
from datetime import datetime, timezone
import openpyxl
from loguru import logger

from p01.config import config

def hash_excel_content(path: Path) -> tuple[str, int]:
    logger.info("extracting workbook hash")
    workbook_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    logger.info(f"workbook hash extracted: {workbook_hash}")

    logger.info("counting workbook total rows data")
    row_num = 0
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook:
            rows = sheet.iter_rows(values_only=True)
            next(rows, None)
            row_num += sum(any(value is not None for value in row) for row in rows)
    finally:
        workbook.close()
    logger.info(f"total data counted: {row_num}")

    return workbook_hash, row_num


def load_manifest() -> dict:
    with config.manifest_path.open("r") as f:
        return yaml.safe_load(f)


def save_manifest(manifest: dict) -> None:
    with config.manifest_path.open("w") as f:
        yaml.safe_dump(manifest, f, sort_keys=False)


def add_file(
    manifest: dict,
    dataset: str,
    filename: str,
    file_hash: str,
    rows: int,
) -> None:
    manifest["datasets"][dataset]["files"] = [
        {
            "filename": filename,
            "hash": file_hash,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
            "rows": rows,
        }
    ]


def main():
    logger.info("starting process")

    workbook_hash, row_num = hash_excel_content(config.sample_data_path)

    logger.info("extracting latest manifest file")
    manifest = load_manifest()

    logger.info("adding new data into manifest")
    add_file(manifest, "online_retail", config.sample_data_path.name, workbook_hash, row_num)

    logger.info("storing manifest file")
    save_manifest(manifest)


if __name__ == "__main__":
    raise SystemExit(main())