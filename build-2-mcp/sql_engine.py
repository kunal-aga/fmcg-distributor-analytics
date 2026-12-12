# The SQL engine: DuckDB in memory, reading the dbt marts as Parquet from Azure storage (the account in STORAGE_ACCOUNT).
# server.py uses only DIALECT, run_select and list_columns, so another engine can replace this file.
import datetime
import decimal
import logging
import os
import sys
import threading
import time

import duckdb

DIALECT = "DuckDB"

log = logging.getLogger(__name__)

account = os.environ.get("STORAGE_ACCOUNT") or sys.exit("STORAGE_ACCOUNT is not set, e.g. export STORAGE_ACCOUNT=storage<org>dev")
analytics = "az://focus-erp-data-analytics"

con = duckdb.connect()
con.sql("INSTALL azure; LOAD azure")
# Signs in with az login locally, or as the managed identity in AZURE_CLIENT_ID when hosted.
# Scoped to the analytics container, so queries can't read raw data.
client_id = os.environ.get("AZURE_CLIENT_ID")
provider = f"managed_identity, CLIENT_ID '{client_id}'" if client_id else "credential_chain"
con.sql(f"CREATE SECRET (TYPE azure, PROVIDER {provider}, ACCOUNT_NAME '{account}', SCOPE '{analytics}/')")
con.sql("CREATE SCHEMA marts")
for (m,) in con.sql(f"SELECT parse_filename(file, true) FROM glob('{analytics}/marts/*.parquet')").fetchall():
    con.sql(f"CREATE VIEW marts.{m} AS SELECT * FROM '{analytics}/marts/{m}.parquet'")
# No reading of local files (keys, config) from a query.
con.sql("SET disabled_filesystems = 'LocalFileSystem'")


def _jsonable(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    return value


def run_select(sql: str, max_rows: int, timeout_s: float) -> tuple[list[str], list[list], bool]:
    """Run one SELECT. Returns column names, at most max_rows rows, and whether more rows existed."""
    statements = con.extract_statements(sql)
    if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
        raise ValueError("Only a single SELECT statement is allowed.")
    log.info("query: %s", " ".join(sql.split()))
    cur = con.cursor()
    timer = threading.Timer(timeout_s, cur.interrupt)
    start = time.perf_counter()
    timer.start()
    try:
        cur.execute(sql)
        rows = cur.fetchmany(max_rows + 1)
    except duckdb.InterruptException:
        raise TimeoutError(f"Query stopped after {timeout_s:.0f} seconds. Narrow it down or aggregate more.") from None
    finally:
        timer.cancel()
    log.info("query done: rows=%d duration_ms=%.0f", len(rows), (time.perf_counter() - start) * 1000)
    columns = [d[0] for d in cur.description]
    return columns, [[_jsonable(v) for v in r] for r in rows[:max_rows]], len(rows) > max_rows


def list_columns() -> list[tuple[str, str, str]]:
    """(table, column, type) for every mart, in column order."""
    return con.cursor().sql(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = 'marts' ORDER BY table_name, ordinal_position"
    ).fetchall()
