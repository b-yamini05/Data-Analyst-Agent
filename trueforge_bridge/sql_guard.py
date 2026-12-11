"""Bounded read-only SQLite execution for the demo connector."""
from __future__ import annotations
import sqlite3
import time

ALLOWED_RELATIONS = frozenset({"regions", "customers", "products", "orders", "order_items", "completed_sales"})
ALLOWED_FUNCTIONS = frozenset({
    "abs", "avg", "count", "sum", "total", "min", "max", "round", "coalesce",
    "ifnull", "nullif", "date", "datetime", "strftime", "julianday", "unixepoch",
    "lower", "upper", "length", "substr", "substring", "trim", "ltrim", "rtrim",
    "replace", "like", "glob", "instr", "typeof", "row_number", "rank", "dense_rank",
    "lag", "lead", "first_value", "last_value", "ntile", "percent_rank", "cume_dist",
})


def _authorize(action, arg1, arg2, database, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if database == "main" and (arg1 or "").lower() in ALLOWED_RELATIONS else sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK if (arg2 or "").lower() in ALLOWED_FUNCTIONS else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


def bounded_select(connection: sqlite3.Connection, sql: str, *, max_rows: int = 500, timeout: float = 3.0):
    """Return column names, bounded tuples and truncation flag; no total-count query."""
    if not 1 <= max_rows <= 1000 or not 0 < timeout <= 10:
        raise ValueError("Invalid query bounds.")
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 8000:
        raise ValueError("Provide one SQL statement of at most 8000 characters.")
    deadline = time.monotonic() + timeout
    old_length = connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
    old_columns = connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 64)
    connection.set_authorizer(_authorize)
    connection.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
    cursor = None
    try:
        cursor = connection.execute(sql)
        if cursor.description is None:
            raise ValueError("A SELECT result is required.")
        names = [column[0] for column in cursor.description]
        if len(names) > 30 or len(set(names)) != len(names):
            raise ValueError("Use at most 30 uniquely named result columns.")
        rows = [tuple(row) for row in cursor.fetchmany(max_rows + 1)]
        return names, rows[:max_rows], len(rows) > max_rows
    finally:
        if cursor is not None:
            cursor.close()
        connection.set_progress_handler(None, 0)
        connection.set_authorizer(None)
        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, old_length)
        connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, old_columns)
