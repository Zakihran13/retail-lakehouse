"""Smoke test for the raw-data ingestion flow."""

import hashlib
from pathlib import Path
from packaging.requirements import Requirement

import pytest


def test_load_raw_module_exists():
    """Verify the load_raw module file exists."""
    load_raw_path = Path("src/p01/ingest/load_raw.py")
    assert load_raw_path.exists(), f"load_raw.py should exist at {load_raw_path}"
    print("✓ load_raw.py module file exists")


def test_data_directory_exists():
    """Verify the data directory exists and is accessible."""
    data_dir = Path("data")
    assert data_dir.exists(), "data directory should exist"
    assert data_dir.is_dir(), "data should be a directory"
    print("✓ data directory exists")


def test_config_module_exists():
    """Verify the config module exists."""
    config_path = Path("src/p01/config.py")
    assert config_path.exists(), f"config.py should exist at {config_path}"
    print("✓ config.py module file exists")


def test_sample_data_exist():
    """verifying existance of sample data"""
    sampla_path = Path("data/sample.xlsx")
    assert sampla_path.exists(), f"sample.xlsx file should exist at {sampla_path}"
    print("✓ sample.xlsx file exists")


def test_insert_sample_data():
    """testing to insert sample data if it exist"""
    from p01.ingest.load_raw import load
    from data.sample import create_sample
    
    sampla_path = Path("data/sample.xlsx")
    sample_temp_path = Path("data/sample_temp.xlsx")
    db_path = Path("data/debug/retail_temp.duckdb")

    create_sample(sampla_path, sample_temp_path, sample_size=100)

    expected = hashlib.sha256(sample_temp_path.read_bytes()).hexdigest()
    inserted, total = load(sample_temp_path, db_path, expected_sha256=expected)

    assert inserted > 0
    assert total > 0

    sample_temp_path.unlink()
    db_path.unlink()


