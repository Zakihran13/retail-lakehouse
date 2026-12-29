import subprocess
import sys
import tomllib
from importlib import import_module
from pathlib import Path

cli = import_module("p01.main")


def test_main_delegates_to_raw_ingestion_and_returns_its_status(monkeypatch):
    monkeypatch.setattr(cli, "ingest_main", lambda: 7)

    assert cli.main() == 7


def test_module_entry_point_exposes_ingestion_options():
    result = subprocess.run(
        [sys.executable, "-m", "p01.main", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "--source" in result.stdout
    assert "--db" in result.stdout
    assert "--no-create-db" in result.stdout


def test_console_script_points_to_main_module():
    project = Path(__file__).resolve().parents[2] / "pyproject.toml"
    with project.open("rb") as file:
        config = tomllib.load(file)

    assert config["project"]["scripts"]["p01"] == "p01.main:main"
