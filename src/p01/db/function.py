import duckdb
from p01.db.statement import LOAD_DATA_10

def load_data_10(db_path: str, stmt: str = LOAD_DATA_10):
    with duckdb.connect(db_path) as con:
        return con.execute(stmt).df()