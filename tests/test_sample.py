import hashlib

import openpyxl
import pytest

from data.sample import create_sample, invoice_type
from p01.config import config
from scripts.sample_fixtures import hash_excel_content, load_manifest


def test_create_sample_preserves_sheets_and_samples_data(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "sample.xlsx"
    workbook = openpyxl.Workbook(write_only=True)
    for name, count in (("first", 10_003), ("second", 10_002), ("short", 3)):
        sheet = workbook.create_sheet(name)
        sheet.append(("id", "value"))
        for row in range(count):
            sheet.append((row, f"value-{row}"))
    workbook.save(source)

    create_sample(source, destination)

    result = openpyxl.load_workbook(destination, read_only=True, data_only=True)
    try:
        assert result.sheetnames == ["first", "second", "short"]
        total = 0
        for name, count in (("first", 10_003), ("second", 10_002), ("short", 3)):
            rows = list(result[name].iter_rows(values_only=True))
            assert rows[0] == ("id", "value")
            data = rows[1:]
            total += len(data)
            assert len(data) <= count
            ids = [row[0] for row in data]
            assert len(set(ids)) == len(ids)
            assert ids == sorted(ids)
            assert all(value == f"value-{row_id}" for row_id, value in data)
            if name == "short":
                assert ids == [0, 1, 2]
        assert total == 10_000
    finally:
        result.close()


def make_invoice_workbook(path, sheets):
    workbook = openpyxl.Workbook(write_only=True)
    for name, header, codes in sheets:
        sheet = workbook.create_sheet(name)
        sheet.append(header)
        for index, code in enumerate(codes):
            sheet.append((index, code))
    workbook.save(path)


def read_rows(path):
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {
            sheet.title: list(sheet.iter_rows(values_only=True))
            for sheet in workbook.worksheets
        }
    finally:
        workbook.close()


def test_create_sample_guarantees_invoice_types_per_sheet(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "sample.xlsx"
    make_invoice_workbook(source, [
        ("first", ("id", "Invoice"), [100] * 100 + ["C100", "A100", "X100"]),
        ("second", ("id", "InvoiceNo"), [200] * 100 + ["c200", "a200"]),
    ])

    create_sample(source, destination, sample_size=10)

    rows = read_rows(destination)
    assert sum(len(sheet) - 1 for sheet in rows.values()) == 10
    assert rows["first"][0] == ("id", "Invoice")
    assert rows["second"][0] == ("id", "InvoiceNo")
    assert {row[1] for row in rows["first"][1:]} == {100, "C100", "A100", "X100"}
    assert {row[1] for row in rows["second"][1:]} == {200, "c200", "a200"}
    assert all([row[0] for row in sheet[1:]] == sorted(row[0] for row in sheet[1:]) for sheet in rows.values())


def test_create_sample_guarantees_all_types_when_limit_is_smaller(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "sample.xlsx"
    make_invoice_workbook(source, [
        ("first", ("id", "Invoice"), [100] * 50 + ["C100", "A100"]),
        ("second", ("id", "Invoice"), [200] * 50 + ["C200", "A200"]),
    ])

    create_sample(source, destination, sample_size=3)

    rows = read_rows(destination)
    codes = [row[1] for sheet in rows.values() for row in sheet[1:]]
    assert len(codes) == 3
    assert {invoice_type(code) for code in codes} == {"numeric", "C", "A"}


def test_create_sample_is_reproducible(tmp_path):
    source = tmp_path / "source.xlsx"
    first = tmp_path / "first.xlsx"
    second = tmp_path / "second.xlsx"
    make_invoice_workbook(source, [
        ("first", ("id", "Invoice"), list(range(100)) + ["C100", "A100"]),
    ])

    create_sample(source, first, sample_size=10)
    create_sample(source, second, sample_size=10)

    assert read_rows(first) == read_rows(second)


def test_create_sample_rejects_limit_that_cannot_fit_all_types(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "sample.xlsx"
    make_invoice_workbook(source, [
        ("first", ("id", "Invoice"), [100, "C100", "A100"]),
    ])
    destination.write_bytes(b"existing")

    with pytest.raises(ValueError, match="cannot include all invoice-code types"):
        create_sample(source, destination, sample_size=2)

    assert destination.read_bytes() == b"existing"


def test_create_sample_keeps_all_rows_below_limit_and_manifest_counts_data(tmp_path):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "sample.xlsx"
    make_invoice_workbook(source, [
        ("first", ("id", "Invoice"), [100, "C100", "A100"]),
        ("second", ("id", "Invoice"), [200]),
    ])
    workbook = openpyxl.load_workbook(source)
    workbook["second"].append((None, None))
    workbook.save(source)
    workbook.close()

    create_sample(source, destination, sample_size=10)

    assert sum(len(sheet) - 1 for sheet in read_rows(destination).values()) == 4
    assert hash_excel_content(destination) == (
        hashlib.sha256(destination.read_bytes()).hexdigest(), 4
    )


def test_checked_in_sample_has_all_invoice_types_and_matches_manifest():
    rows = read_rows(config.sample_data_path)

    assert sum(len(sheet) - 1 for sheet in rows.values()) == 10_000
    for sheet in rows.values():
        assert {invoice_type(row[0]) for row in sheet[1:]} == {"numeric", "C", "A"}

    file_hash, row_count = hash_excel_content(config.sample_data_path)
    manifest_file = load_manifest()["datasets"]["online_retail"]["files"][-1]
    assert manifest_file["hash"] == file_hash
    assert manifest_file["rows"] == row_count
