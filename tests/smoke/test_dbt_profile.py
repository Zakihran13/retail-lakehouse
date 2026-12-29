import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def dbt_debug(cwd, *args, database_path=None):
    env = os.environ.copy()
    env.pop("DBT_DUCKDB_PATH", None)
    env.pop("DBT_PROFILES_DIR", None)
    if database_path is not None:
        env["DBT_DUCKDB_PATH"] = str(database_path)
    return subprocess.run(
        [sys.executable, "-c", "from dbt.cli.main import cli; cli()", "debug", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_dbt_profile_resolves_same_database_from_root_and_project(tmp_path):
    project = tmp_path / "dbt"
    project.mkdir()
    (tmp_path / "data").mkdir()
    for name in ("dbt_project.yml", "profiles.yml"):
        shutil.copy2(ROOT / "dbt" / name, project / name)

    for cwd, args in (
        (tmp_path, ("--project-dir", "dbt", "--profiles-dir", "dbt")),
        (project, ()),
    ):
        result = dbt_debug(cwd, *args)
        assert result.returncode == 0, result.stdout + result.stderr
        assert (tmp_path / "data" / "retail.duckdb").is_file()
        assert not (project / "data").exists()


def test_dbt_profile_allows_database_override(tmp_path):
    project = tmp_path / "dbt"
    project.mkdir()
    for name in ("dbt_project.yml", "profiles.yml"):
        shutil.copy2(ROOT / "dbt" / name, project / name)
    database = tmp_path / "override.duckdb"

    result = dbt_debug(project, database_path=database)

    assert result.returncode == 0, result.stdout + result.stderr
    assert database.is_file()
    assert not (tmp_path / "data").exists()
