"""Tests for environment-backed configuration."""

from p01.config import P01Config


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
