import hashlib
from datetime import datetime

import duckdb
import openpyxl
import pytest
import yaml

from p01.db.db_loader import MissingDatabaseError
from p01.ingest import load_raw
from p01.utils.checksum import ChecksumMismatchError
from scripts import load_fixtures


@pytest.fixture
def fixture_paths(tmp_path, monkeypatch):
    source = tmp_path / "sample.xlsx"
    manifest = tmp_path / "MANIFEST.yaml"
    database = tmp_path / "debug" / "temp.duckdb"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(("Invoice", "StockCode", "InvoiceDate", "Quantity", "Price"))
    sheet.append((100, "SKU", datetime(2024, 1, 1), 1, 2.5))
    workbook.save(source)
    workbook.close()
    monkeypatch.setattr(
        type(load_fixtures.config), "manifest_path", property(lambda _: manifest)
    )
    monkeypatch.setattr(
        type(load_fixtures.config), "sample_data_path", property(lambda _: source)
    )
    monkeypatch.setattr(
        type(load_fixtures.config), "temp_db_path", property(lambda _: database)
    )
    return source, manifest, database


def write_manifest(manifest, checksum):
    manifest.write_text(
        yaml.safe_dump({"datasets": {"online_retail": {"files": [{"hash": checksum}]}}})
    )


def test_checksum_mismatch_reports_both_hashes_and_leaves_database_untouched(fixture_paths):
    source, manifest, database = fixture_paths
    write_manifest(manifest, "expected-hash")
    database.parent.mkdir()
    database.write_bytes(b"existing database")

    with pytest.raises(load_fixtures.FixtureChecksumError) as error:
        load_fixtures.load(source, database)

    message = str(error.value)
    assert "expected-hash" in message
    assert hashlib.sha256(source.read_bytes()).hexdigest() in message
    assert str(source) in message
    assert str(manifest) in message
    assert "uv run python scripts/sample_fixtures.py" in message
    assert database.read_bytes() == b"existing database"


def test_checksum_mismatch_cli_exits_nonzero_without_creating_database(fixture_paths):
    _, manifest, database = fixture_paths
    write_manifest(manifest, "expected-hash")

    assert load_fixtures.main() == 1
    assert not database.parent.exists()


def test_matching_checksum_loads_fixture(fixture_paths):
    source, manifest, database = fixture_paths
    write_manifest(manifest, hashlib.sha256(source.read_bytes()).hexdigest())

    assert load_fixtures.main() == 0
    assert not database.exists()


def test_missing_manifest_checksum_is_explicit(fixture_paths):
    _, manifest, database = fixture_paths
    manifest.write_text("datasets:\n  online_retail:\n    files: []\n")

    with pytest.raises(ValueError, match="No fixture checksum found"):
        load_fixtures.load_manifest()
    assert not database.exists()


def test_fixture_cli_missing_required_env_exits_two_before_loading(fixture_paths, monkeypatch):
    _, _, database = fixture_paths
    monkeypatch.delenv("P01_SOURCE_PATH", raising=False)
    monkeypatch.setattr(load_fixtures.config, "source_path", "")
    messages = []
    monkeypatch.setattr(load_fixtures.logger, "error", messages.append)

    assert load_fixtures.main(["--require-env", "P01_SOURCE_PATH"]) == 2
    assert messages == ["Missing required environment variable(s): P01_SOURCE_PATH"]
    assert not database.parent.exists()


def test_fixture_cli_required_env_passes_with_overrides(fixture_paths, monkeypatch):
    source, manifest, database = fixture_paths
    write_manifest(manifest, hashlib.sha256(source.read_bytes()).hexdigest())
    monkeypatch.setenv("FIXTURE_READY", "yes")
    override = database.parent / "override.duckdb"

    assert load_fixtures.main([
        "--source", str(source), "--db", str(override), "--require-env", "FIXTURE_READY",
    ]) == 0
    assert not override.exists()


def test_raw_and_fixture_share_the_same_checksum_error(fixture_paths):
    source, manifest, database = fixture_paths
    write_manifest(manifest, "expected-hash")

    assert load_fixtures.FixtureChecksumError is ChecksumMismatchError
    with pytest.raises(ChecksumMismatchError) as error:
        load_raw.load(source, database)

    assert "expected-hash" in str(error.value)
    assert hashlib.sha256(source.read_bytes()).hexdigest() in str(error.value)
    assert str(manifest) in str(error.value)
    assert not database.parent.exists()


def test_raw_fixture_uses_manifest_instead_of_downloaded_workbook_pin(fixture_paths, monkeypatch):
    source, manifest, database = fixture_paths
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    write_manifest(manifest, expected)
    monkeypatch.setattr(load_raw.config, "workbook_sha", "different-downloaded-workbook")

    assert load_raw.load(source, database) == (1, 1)
    assert database.exists()


def test_raw_external_workbook_uses_configured_pin(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    external = source.with_name("external.xlsx")
    source.rename(external)
    monkeypatch.setattr(load_raw.config, "workbook_sha", "expected-hash")

    with pytest.raises(ChecksumMismatchError, match="P01_WORKBOOK_SHA256"):
        load_raw.load(external, database)
    assert not database.parent.exists()


def test_raw_explicit_checksum_overrides_config_and_manifest(fixture_paths, monkeypatch):
    source, manifest, database = fixture_paths
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    write_manifest(manifest, "wrong-fixture-hash")
    monkeypatch.setattr(load_raw.config, "workbook_sha", "wrong-config-hash")

    assert load_raw.load(source, database, expected_sha256=expected) == (1, 1)
    assert database.exists()


def test_raw_unpinned_external_workbook_remains_supported(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    external = source.with_name("external.xlsx")
    source.rename(external)
    monkeypatch.setattr(load_raw.config, "workbook_sha", "")

    assert load_raw.load(external, database) == (1, 1)


def test_raw_checksum_mismatch_cli_exits_nonzero(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    monkeypatch.setattr(
        "sys.argv",
        ["p01.ingest.load_raw", "--source", str(source), "--db", str(database),
         "--expected-sha256", "expected-hash"],
    )

    assert load_raw.main() == 1
    assert not database.parent.exists()


def test_raw_warns_before_creating_missing_database_and_parent(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    warnings = []
    monkeypatch.setattr(load_raw.logger, "warning", warnings.append)

    assert load_raw.load(source, database, expected_sha256=hashlib.sha256(source.read_bytes()).hexdigest()) == (1, 1)

    assert database.is_file()
    assert any(str(database.parent) in message and "creating it" in message for message in warnings)
    assert any(str(database) in message and "creating a new database" in message for message in warnings)


def test_raw_strict_mode_rejects_missing_database_without_creating_parent(fixture_paths):
    source, _, database = fixture_paths

    with pytest.raises(MissingDatabaseError) as error:
        load_raw.load(source, database, expected_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), create_db=False)

    assert str(database) in str(error.value)
    assert "--create-db" in str(error.value)
    assert not database.parent.exists()


def test_raw_strict_mode_accepts_existing_database(fixture_paths):
    source, _, database = fixture_paths
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    database.parent.mkdir()
    duckdb.connect(str(database)).close()

    assert load_raw.load(source, database, expected_sha256=expected, create_db=False) == (1, 1)


def test_raw_strict_cli_exits_nonzero_for_missing_database(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    monkeypatch.setattr(
        "sys.argv",
        ["p01.ingest.load_raw", "--source", str(source), "--db", str(database),
         "--expected-sha256", hashlib.sha256(source.read_bytes()).hexdigest(), "--no-create-db"],
    )

    assert load_raw.main() == 1
    assert not database.parent.exists()


@pytest.mark.parametrize(
    ("column", "invalid", "field"),
    [(4, "bad-quantity", "quantity"), (5, "bad-price", "unit_price"),
     (3, "bad-date", "invoice_ts_local"), (1, "", "invoice_no")],
)
def test_raw_row_errors_report_workbook_database_sheet_row_and_field(
    fixture_paths, column, invalid, field
):
    source, _, database = fixture_paths
    workbook = openpyxl.load_workbook(source)
    sheet = workbook.active
    sheet.title = "BadSheet"
    sheet.cell(2, column, invalid)
    workbook.save(source)
    workbook.close()
    expected = hashlib.sha256(source.read_bytes()).hexdigest()

    with pytest.raises(load_raw.RowValidationError) as error:
        load_raw.load(source, database, expected_sha256=expected)

    message = str(error.value)
    assert str(source) in message
    assert str(database) in message
    assert "BadSheet!2" in message
    assert field in message
    assert error.value.sheet == "BadSheet"
    assert error.value.row_no == 2
    assert isinstance(error.value.__cause__, ValueError)


def test_raw_invalid_workbook_reports_stage_and_original_error(fixture_paths):
    source, _, database = fixture_paths
    source.write_bytes(b"not an Excel workbook")
    expected = hashlib.sha256(source.read_bytes()).hexdigest()

    with pytest.raises(load_raw.IngestionError) as error:
        load_raw.load(source, database, expected_sha256=expected)

    assert "reading the workbook" in str(error.value)
    assert str(source) in str(error.value)
    assert str(database) in str(error.value)
    assert error.value.__cause__ is not None


def test_raw_database_error_reports_path_and_operation(fixture_paths):
    source, _, database = fixture_paths
    database.parent.mkdir()
    database.write_bytes(b"not a DuckDB database")
    expected = hashlib.sha256(source.read_bytes()).hexdigest()

    with pytest.raises(load_raw.IngestionError) as error:
        load_raw.load(source, database, expected_sha256=expected)

    assert "connecting to DuckDB" in str(error.value)
    assert str(database) in str(error.value)
    assert isinstance(error.value.__cause__, duckdb.Error)
    assert database.read_bytes() == b"not a DuckDB database"


def test_raw_cli_logs_row_error_without_traceback(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    workbook = openpyxl.load_workbook(source)
    workbook.active.cell(2, 4, "bad-quantity")
    workbook.save(source)
    workbook.close()
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    monkeypatch.setattr(
        "sys.argv",
        ["p01.ingest.load_raw", "--source", str(source), "--db", str(database),
         "--expected-sha256", expected],
    )
    messages = []
    monkeypatch.setattr(load_raw.logger, "error", messages.append)

    assert load_raw.main() == 1
    assert len(messages) == 1
    assert "quantity" in messages[0]
    assert "bad-quantity" in messages[0]
    assert "Traceback" not in messages[0]


def test_raw_batch_error_reports_operation_and_last_source_row(fixture_paths, monkeypatch):
    source, _, database = fixture_paths
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    monkeypatch.setattr(load_raw, "INSERT", "insert into missing_table values (1)")

    with pytest.raises(load_raw.IngestionError) as error:
        load_raw.load(source, database, batch_size=1, expected_sha256=expected)

    assert "inserting a batch of 1 rows ending at Sheet!2" in str(error.value)
    assert str(database) in str(error.value)
    assert isinstance(error.value.__cause__, duckdb.Error)


def test_raw_cli_missing_required_env_exits_two(fixture_paths, monkeypatch):
    _, _, database = fixture_paths
    monkeypatch.delenv("CUSTOM_REQUIRED", raising=False)
    monkeypatch.setattr("sys.argv", ["p01.ingest.load_raw", "--require-env", "CUSTOM_REQUIRED"])

    assert load_raw.main() == 2
    assert not database.parent.exists()
