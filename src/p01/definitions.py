from pathlib import Path

from dagster import Definitions, MaterializeResult, asset, define_asset_job

from p01.config import config
from p01.ingest.load_raw import load


@asset(group_name="retail")
def raw_invoice_lines() -> MaterializeResult:
    """Load the configured workbook into the raw DuckDB invoice table."""
    source = Path(config.source_path or config.sample_data_path)
    db_path = Path(config.duckdb_path or "data/retail.duckdb")
    inserted, total = load(source, db_path)
    return MaterializeResult(
        metadata={"source": str(source), "database": str(db_path), "inserted": inserted, "total": total}
    )


ingest_retail = define_asset_job("ingest_retail", selection=[raw_invoice_lines])

defs = Definitions(assets=[raw_invoice_lines], jobs=[ingest_retail])