"""Create a workbook containing a random sample from each source worksheet."""

import random
from pathlib import Path

import openpyxl
from loguru import logger


def create_sample(
    source: Path, destination: Path, sample_size: int = 10_000, seed: int = 42
) -> None:
    range = random.Random(seed)
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    sample_book = openpyxl.Workbook(write_only=True)
    try:
        for sheet in workbook.worksheets:
            sample_sheet = sample_book.create_sheet(sheet.title)
            rows = sheet.iter_rows(values_only=True)
            header = next(rows, None)
            if header is not None:
                sample_sheet.append(header)

            sample = []
            for row_no, row in enumerate(rows):
                if row_no < sample_size:
                    sample.append((row_no, row))
                else:
                    if not seed:
                        index = random.randrange(row_no + 1)
                    else:
                        index = range.randrange(row_no + 1)

                    if index < sample_size:
                        sample[index] = (row_no, row)

            for _, row in sorted(sample):
                sample_sheet.append(row)
            logger.info(f"Sampled {len(sample)} rows from {sheet.title}")

        sample_book.save(destination)
    finally:
        workbook.close()
        sample_book.close()


if __name__ == "__main__":
    create_sample(Path("data/online_retail_II.xlsx"), Path("data/sample.xlsx"))
