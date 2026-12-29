"""Create a workbook with a bounded sample that preserves invoice-code types."""

import random
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from loguru import logger
from openpyxl.workbook.workbook import Workbook

from p01.config import COLUMNS
from p01.utils.helper import norm, text

SampleRow = tuple[int, str | None, tuple[Any, ...]]


@dataclass
class SheetStats:
    title: str
    header: tuple[Any, ...] | None
    invoice_column: int | None
    rows: int = 0
    types: Counter[str | None] = field(default_factory=Counter)

    @property
    def required_types(self) -> set[str | None]:
        known = {code for code in self.types if code is not None}
        return known or (set(self.types) if self.rows else set())


def invoice_type(value: object) -> str | None:
    code = text(value)
    if not code:
        return None
    if code.isdecimal():
        return "numeric"
    prefix = ""
    for character in code:
        if not character.isalpha():
            break
        prefix += character
    return prefix.upper() if prefix else "other"


def sheet_stats(workbook: Workbook) -> list[SheetStats]:
    sheets = []
    for sheet in workbook.worksheets:
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        invoice_column = next(
            (
                index
                for index, value in enumerate(header or ())
                if value is not None and COLUMNS.get(norm(value)) == "invoice_no"
            ),
            None,
        )
        stats = SheetStats(sheet.title, header, invoice_column)
        for row in rows:
            if all(value is None for value in row):
                continue
            stats.rows += 1
            code = invoice_type(row[invoice_column]) if invoice_column is not None else None
            stats.types[code] += 1
        sheets.append(stats)
    return sheets


def sample_quotas(
    sheets: list[SheetStats], sample_size: int
) -> tuple[dict[str, int], dict[str, set[str | None]]]:
    all_types = {code for sheet in sheets for code in sheet.required_types if code is not None}
    if len(all_types) > sample_size:
        raise ValueError(
            f"sample_size={sample_size} cannot include all invoice-code types: "
            f"{', '.join(sorted(all_types))}"
        )

    required: dict[str, set[str | None]] = {sheet.title: set() for sheet in sheets}
    if sum(len(sheet.required_types) for sheet in sheets) <= sample_size:
        for sheet in sheets:
            required[sheet.title] = sheet.required_types
    else:
        for code in sorted(all_types):
            candidates = [sheet for sheet in sheets if code in sheet.required_types]
            chosen = min(candidates, key=lambda sheet: len(required[sheet.title]))
            required[chosen.title].add(code)

    quotas = {sheet.title: len(required[sheet.title]) for sheet in sheets}
    remaining = sample_size - sum(quotas.values())
    for sheet in sheets:
        if remaining and sheet.rows and not quotas[sheet.title]:
            quotas[sheet.title] = 1
            remaining -= 1

    active = [sheet for sheet in sheets if quotas[sheet.title] < sheet.rows]
    while remaining and active:
        share = max(1, remaining // len(active))
        for sheet in active:
            extra = min(share, sheet.rows - quotas[sheet.title], remaining)
            quotas[sheet.title] += extra
            remaining -= extra
            if not remaining:
                break
        active = [sheet for sheet in active if quotas[sheet.title] < sheet.rows]
    return quotas, required


def create_sample(
    source: Path, destination: Path, sample_size: int = 10_000, seed: int = 42
) -> None:
    if sample_size < 0:
        raise ValueError("sample_size must not be negative")
    rng = random.Random(seed)
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    sample_book = openpyxl.Workbook(write_only=True)
    try:
        sheets = sheet_stats(workbook)
        quotas, required = sample_quotas(sheets, sample_size)
        for stats in sheets:
            sample_sheet = sample_book.create_sheet(stats.title)
            if stats.header is not None:
                sample_sheet.append(stats.header)
            quota = quotas[stats.title]
            if not quota:
                continue

            rows = iter(workbook[stats.title].iter_rows(values_only=True))
            next(rows, None)
            sample: list[SampleRow] = []
            representatives: dict[str | None, SampleRow] = {}
            seen_types: Counter[str | None] = Counter()
            seen = 0
            for row_no, row in enumerate(rows, start=2):
                if all(value is None for value in row):
                    continue
                seen += 1
                code = (
                    invoice_type(row[stats.invoice_column])
                    if stats.invoice_column is not None
                    else None
                )
                if code in required[stats.title]:
                    seen_types[code] += 1
                    if rng.randrange(seen_types[code]) == 0:
                        representatives[code] = (row_no, code, row)
                if len(sample) < quota:
                    sample.append((row_no, code, row))
                else:
                    index = rng.randrange(seen)
                    if index < quota:
                        sample[index] = (row_no, code, row)

            selected_types = Counter(code for _, code, _ in sample)
            for code in sorted(required[stats.title], key=lambda value: value or ""):
                if selected_types[code]:
                    continue
                replaceable = [
                    index
                    for index, (_, selected_code, _) in enumerate(sample)
                    if selected_code not in required[stats.title]
                    or selected_types[selected_code] > 1
                ]
                index = replaceable[rng.randrange(len(replaceable))]
                _, previous_code, _ = sample[index]
                selected_types[previous_code] -= 1
                sample[index] = representatives[code]
                selected_types[code] += 1

            for _, _, row in sorted(sample):
                sample_sheet.append(row)
            logger.info(f"Sampled {len(sample)} rows from {stats.title}")

        sample_book.save(destination)
    finally:
        workbook.close()
        sample_book.close()


if __name__ == "__main__":
    create_sample(Path("data/online_retail_II.xlsx"), Path("data/sample.xlsx"))
