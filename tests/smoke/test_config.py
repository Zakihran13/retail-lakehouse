"""Tests for environment-backed configuration."""

import pytest

from p01.config import MissingEnvironmentError, P01Config


def test_documented_optional_settings_load_from_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("P01_LATE_LOOKBACK_DAYS", raising=False)
    monkeypatch.delenv("P01_SOURCE_PATH", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("P01_LATE_LOOKBACK_DAYS=14\nP01_SOURCE_PATH=data/sample.xlsx\n")

    settings = P01Config(_env_file=env_file)

    assert settings.late_lookback_days == "14"
    assert settings.source_path == "data/sample.xlsx"


def test_environment_overrides_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("P01_LATE_LOOKBACK_DAYS=14\n")
    monkeypatch.setenv("P01_LATE_LOOKBACK_DAYS", "7")

    settings = P01Config(_env_file=env_file)

    assert settings.late_lookback_days == "7"


def test_require_env_names_all_missing_keys_without_exposing_values(tmp_path, monkeypatch):
    monkeypatch.delenv("P01_SOURCE_PATH", raising=False)
    monkeypatch.delenv("P01_DUCKDB_PATH", raising=False)
    monkeypatch.delenv("CUSTOM_REQUIRED", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("P01_SOURCE_PATH=   \n")
    settings = P01Config(_env_file=env_file)

    with pytest.raises(MissingEnvironmentError) as error:
        settings.require_env("P01_SOURCE_PATH", "P01_DUCKDB_PATH", "CUSTOM_REQUIRED")

    assert error.value.names == ["P01_SOURCE_PATH", "P01_DUCKDB_PATH", "CUSTOM_REQUIRED"]
    assert "P01_SOURCE_PATH, P01_DUCKDB_PATH, CUSTOM_REQUIRED" in str(error.value)


def test_require_env_accepts_known_dotenv_and_custom_process_values(tmp_path, monkeypatch):
    monkeypatch.delenv("P01_SOURCE_PATH", raising=False)
    monkeypatch.setenv("CUSTOM_REQUIRED", "configured")
    env_file = tmp_path / ".env"
    env_file.write_text("P01_SOURCE_PATH=data/sample.xlsx\n")
    settings = P01Config(_env_file=env_file)

    settings.require_env("P01_SOURCE_PATH", "CUSTOM_REQUIRED")


def test_dotenv_ignores_compose_only_variables(tmp_path, monkeypatch):
    monkeypatch.delenv("P01_DUCKDB_PATH", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("DAGSTER_PORT=3000\nDAGSTER_POSTGRES_PASSWORD=local\n")

    assert P01Config(_env_file=env_file).duckdb_path == ""
