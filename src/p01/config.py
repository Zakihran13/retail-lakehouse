import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class MissingEnvironmentError(ValueError):
    def __init__(self, names: list[str]):
        self.names = names
        super().__init__(f"Missing required environment variable(s): {', '.join(names)}")


# source header -> typed column; keys are normalised (lowercase, single-spaced)
COLUMNS = {
    "invoice": "invoice_no",
    "invoiceno": "invoice_no",
    "invoice no": "invoice_no",
    "stockcode": "stock_code",
    "stock code": "stock_code",
    "invoicedate": "invoice_ts_local",
    "invoice date": "invoice_ts_local",
    "quantity": "quantity",
    "price": "unit_price",
    "unitprice": "unit_price",
    "unit price": "unit_price",
    "customerid": "customer_id",
    "customer id": "customer_id",
    "country": "country",
}


class P01Config(BaseSettings):
    url_source: str = Field(default="", alias="P01_SOURCE_URL")
    duckdb_path: str = Field(default="", alias="P01_DUCKDB_PATH")
    source_sha: str = Field(default="", alias="P01_SOURCE_SHA256")
    workbook_sha: str = Field(default="", alias="P01_WORKBOOK_SHA256")
    source_path: str = Field(default="", alias="P01_SOURCE_PATH")
    as_of_date: str = Field(default="", alias="P01_AS_OF_DATE")
    late_lookback_days: str = Field(default="", alias="P01_LATE_LOOKBACK_DAYS")
    max_late_ratio: str = Field(default="", alias="P01_MAX_LATE_RATIO")
    dagster_home: str = Field(default="", alias="P01_DAGSTER_HOME")
    duckdb_threads: str = Field(default="", alias="P01_DUCKDB_THREADS")
    log_level: str = Field(default="", alias="P01_LOG_LEVEL")

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

    def require_env(self, *names: str) -> None:
        missing = []
        fields = {field.alias: name for name, field in type(self).model_fields.items() if field.alias}
        for name in dict.fromkeys(names):
            field = fields.get(name)
            value = os.environ[name] if name in os.environ else getattr(self, field) if field else None
            if value is None or isinstance(value, str) and not value.strip():
                missing.append(name)
        if missing:
            raise MissingEnvironmentError(missing)

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parents[2]

    @property
    def schema_path(self) -> Path:
        return self.project_root / "data" / "schema.sql"

    @property
    def manifest_path(self):
        return self.project_root / "tests" / "fixtures" / "MANIFEST.yaml"

    @property
    def sample_data_path(self):
        return self.project_root / "data" / "sample.xlsx"

    @property
    def temp_db_path(self):
        return self.project_root / "data" / "debug" / "temp_db.duckdb"


config = P01Config()
