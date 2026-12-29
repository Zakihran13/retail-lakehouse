import hashlib
from pathlib import Path

import yaml


class ChecksumMismatchError(ValueError):
    def __init__(
        self, source: Path, reference: Path | str, expected: str, actual: str, guidance: str
    ):
        super().__init__(
            f"Workbook checksum mismatch for {source}: expected {expected}, got {actual} "
            f"({reference}). No data was loaded. {guidance}"
        )


FixtureChecksumError = ChecksumMismatchError

FIXTURE_GUIDANCE = (
    "If the fixture changed intentionally, regenerate the manifest with "
    "'uv run python scripts/sample_fixtures.py'; otherwise restore the fixture "
    "or investigate the change."
)
WORKBOOK_GUIDANCE = (
    "If the change was intentional, update the supplied checksum or "
    "P01_WORKBOOK_SHA256; otherwise restore the workbook or investigate the change."
)


def manifest_checksum(manifest: Path, filename: str | None = None) -> str:
    with manifest.open("r") as file:
        manifest_data = yaml.safe_load(file)

    datasets = manifest_data.get("datasets") if isinstance(manifest_data, dict) else None
    dataset = datasets.get("online_retail") if isinstance(datasets, dict) else None
    files = dataset.get("files") if isinstance(dataset, dict) else None
    if isinstance(files, list) and files:
        latest = files[-1]
        if filename is not None:
            latest = next(
                (
                    entry for entry in reversed(files)
                    if isinstance(entry, dict) and entry.get("filename") == filename
                ),
                latest if isinstance(latest, dict) and "filename" not in latest else None,
            )
        checksum = latest.get("hash") if isinstance(latest, dict) else None
        if isinstance(checksum, str) and checksum:
            return checksum
    suffix = f" for {filename}" if filename else ""
    raise ValueError(f"No fixture checksum found in {manifest}{suffix}")


def verify_checksum(
    source: Path,
    expected: str | None = None,
    reference: Path | str = "supplied checksum",
    guidance: str = WORKBOOK_GUIDANCE,
) -> str:
    actual = hashlib.sha256(source.read_bytes()).hexdigest()
    if expected is not None and expected != actual:
        raise ChecksumMismatchError(source, reference, expected, actual, guidance)
    return actual
