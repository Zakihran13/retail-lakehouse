from datetime import datetime
import hashlib

import duckdb
import openpyxl
import pytest
from dagster import DagsterInstance, materialize

from p01.config import config
from p01.definitions import defs, raw_invoice_lines
from p01.utils.checksum import ChecksumMismatchError


def test_dagster_exposes_ingestion_job():
    assert defs.resolve_job_def("ingest_retail").name == "ingest_retail"
    assert list(defs.get_repository_def().asset_graph.get_all_asset_keys()) == [raw_invoice_lines.key]


def test_dagster_materializes_and_reloads_raw_invoices(tmp_path, monkeypatch):
    source = tmp_path / "retail.xlsx"
    database = tmp_path / "retail.duckdb"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["InvoiceNo", "StockCode", "InvoiceDate", "Quantity", "Price"])
    sheet.append(["123", "ABC", datetime(2011, 12, 9), 2, 3.5])
    workbook.save(source)
    workbook.close()

    monkeypatch.setattr(config, "source_path", str(source))
    monkeypatch.setattr(config, "duckdb_path", str(database))
    monkeypatch.setattr(config, "workbook_sha", hashlib.sha256(source.read_bytes()).hexdigest())

    with DagsterInstance.ephemeral() as instance:
        first = materialize([raw_invoice_lines], instance=instance)
        second = materialize([raw_invoice_lines], instance=instance)

    assert first.success
    assert second.success
    assert first.asset_materializations_for_node("raw_invoice_lines")[0].metadata["inserted"].value == 1
    assert second.asset_materializations_for_node("raw_invoice_lines")[0].metadata["inserted"].value == 0
    with duckdb.connect(str(database)) as con:
        assert con.execute("select count(*) from raw.invoice_lines").fetchone() == (1,)


def test_dagster_reports_ingestion_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "source_path", str(tmp_path / "missing.xlsx"))
    monkeypatch.setattr(config, "duckdb_path", str(tmp_path / "retail.duckdb"))

    with DagsterInstance.ephemeral() as instance:
        with pytest.raises(FileNotFoundError):
            materialize([raw_invoice_lines], instance=instance)


def test_dagster_reports_checksum_mismatch_without_opening_database(tmp_path, monkeypatch):
    source = tmp_path / "retail.xlsx"
    database = tmp_path / "retail.duckdb"
    source.write_bytes(b"changed workbook")
    monkeypatch.setattr(config, "source_path", str(source))
    monkeypatch.setattr(config, "duckdb_path", str(database))
    monkeypatch.setattr(config, "workbook_sha", "expected-hash")

    with DagsterInstance.ephemeral() as instance:
        with pytest.raises(ChecksumMismatchError):
            materialize([raw_invoice_lines], instance=instance)
    assert not database.exists()
