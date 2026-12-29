import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[2]


def make_project(tmp_path):
    for name in ("Makefile", ".env.example"):
        shutil.copy2(ROOT / name, tmp_path / name)
    (tmp_path / "data").mkdir()
    shutil.copy2(ROOT / "data" / "sample.xlsx", tmp_path / "data" / "sample.xlsx")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    uv = binaries / "uv"
    uv.write_text(
        '#!/bin/sh\nif [ "$1" = "run" ]; then shift; fi\n'
        'if [ "$1" = "sync" ] || [ "$1" = "pip" ]; then exit 0; fi\n'
        'if [ "$1" = "python" ]; then shift; fi\n'
        f'exec "{sys.executable}" "$@"\n'
    )
    uv.chmod(0o755)
    docker = binaries / "docker"
    docker.write_text("#!/bin/sh\nexit 0\n")
    docker.chmod(0o755)
    env = os.environ.copy()
    env.pop("P01_DUCKDB_PATH", None)
    env.pop("P01_SOURCE_PATH", None)
    env["PATH"] = f"{binaries}{os.pathsep}{env['PATH']}"
    return env


def run_make(tmp_path, env, *targets):
    return subprocess.run(
        ["make", *targets], cwd=tmp_path, env=env, capture_output=True, text=True, check=False
    )


def test_clean_setup_and_run_prints_ten_rows_into_example_database(tmp_path):
    env = make_project(tmp_path)

    setup = run_make(tmp_path, env, "setup")
    assert setup.returncode == 0, setup.stdout + setup.stderr
    assert (tmp_path / ".env").is_file()
    result = run_make(tmp_path, env, "run")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "inserted 10000, total 10000" in result.stdout
    checksum = hashlib.sha256((tmp_path / "data" / "sample.xlsx").read_bytes()).hexdigest()
    assert result.stdout.count(checksum) == 10
    with duckdb.connect(str(tmp_path / "data" / "retail.duckdb"), read_only=True) as connection:
        assert connection.execute("select count(*) from raw.invoice_lines").fetchone() == (10000,)


def test_make_run_honors_environment_override(tmp_path):
    env = make_project(tmp_path)
    shutil.copy2(tmp_path / ".env.example", tmp_path / ".env")
    custom = tmp_path / "custom" / "retail.duckdb"
    env["P01_DUCKDB_PATH"] = str(custom)

    result = run_make(tmp_path, env, "run")

    assert result.returncode == 0, result.stdout + result.stderr
    assert custom.is_file()
    assert not (tmp_path / "data" / "retail.duckdb").exists()


def test_make_run_missing_or_blank_required_database_reports_key(tmp_path):
    env = make_project(tmp_path)
    for value in (None, ""):
        if value is None:
            (tmp_path / ".env").unlink(missing_ok=True)
        else:
            (tmp_path / ".env").write_text("P01_DUCKDB_PATH=\n")

        result = run_make(tmp_path, env, "run")

        assert result.returncode == 2, result.stdout + result.stderr
        assert "Missing required environment variable(s): P01_DUCKDB_PATH" in result.stderr
        assert not (tmp_path / "data" / "retail.duckdb").exists()
