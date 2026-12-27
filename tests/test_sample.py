import random

import openpyxl

from data.sample import create_sample


def test_create_sample_preserves_sheets_and_samples_data(tmp_path, monkeypatch):
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "sample.xlsx"
    workbook = openpyxl.Workbook(write_only=True)
    for name, count in (("first", 10_003), ("second", 10_002), ("short", 3)):
        sheet = workbook.create_sheet(name)
        sheet.append(("id", "value"))
        for row in range(count):
            sheet.append((row, f"value-{row}"))
    workbook.save(source)

    monkeypatch.setattr(random, "randrange", lambda stop: 0)
    create_sample(source, destination)

    result = openpyxl.load_workbook(destination, read_only=True, data_only=True)
    try:
        assert result.sheetnames == ["first", "second", "short"]
        for name, count in (("first", 10_003), ("second", 10_002), ("short", 3)):
            rows = list(result[name].iter_rows(values_only=True))
            assert rows[0] == ("id", "value")
            data = rows[1:]
            assert len(data) == min(count, 10_000)
            ids = [row[0] for row in data]
            assert len(set(ids)) == len(ids)
            assert ids == sorted(ids)
            assert all(value == f"value-{row_id}" for row_id, value in data)
            if count > 10_000:
                assert count - 1 in ids
    finally:
        result.close()
