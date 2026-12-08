"""Execute a validated read-only query and load it into pandas."""
from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from config import Config
from database.db_connection import connect, get_connection_config
from utils.sql_validator import validate_select_sql
class QueryExecutionError(RuntimeError):
    """The database rejected the statement or the connection failed."""
@dataclass
class QueryResult:
    frame: pd.DataFrame
    row_count: int
    truncated: bool
    sql: str
class QueryExecutor:
    """Runs one SELECT and caps the frame so a broad query cannot exhaust memory."""
    def __init__(self, max_rows: int | None = None, config=None) -> None:
        self.max_rows = max_rows or Config.MAX_QUERY_ROWS
        self.config = config
    def execute(self, sql: str) -> QueryResult:
        cleaned = validate_select_sql(sql)
        config = self.config or get_connection_config()
        try:
            connection = connect(config)
        except Exception as exc:
            raise QueryExecutionError(str(exc)) from exc
        try:
            frame = pd.read_sql_query(cleaned, connection)
        except Exception as exc:
            raise QueryExecutionError(str(exc)) from exc
        finally:
            connection.close()
        total = int(len(frame))
        truncated = total > self.max_rows
        if truncated:
            frame = frame.iloc[: self.max_rows].copy()
        return QueryResult(frame=frame, row_count=total, truncated=truncated, sql=cleaned)