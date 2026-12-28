import duckdb
from p01.config import config


def load_schema(client, schema_path: str = config.schema_path):
    with open(schema_path, "r") as f:
        schema = f.read()

    return client.execute(schema)

