"""Connections, schema inspection, and SQLite sample-database setup."""
from __future__ import annotations
import logging
import sqlite3
import threading
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import pandas as pd
from config import BASE_DIR, Config, resolve_sqlite_path
logger = logging.getLogger(__name__)
_PACKAGE_DIR = Path(__file__).resolve().parent
_lock = threading.Lock()
_demo_lock = threading.Lock()
DEMO_SQLITE_PATH = "database/analyst.db"
_MAX_TABLES = 40
_MAX_COLUMNS = 30
_COUNT_CAP = 10001
DEMO_TABLES = {"regions", "customers", "products", "orders", "order_items"}
class DatabaseError(RuntimeError):
    """A connection or introspection failure that should reach the user."""
@dataclass
class ConnectionConfig:
    db_type: str = "sqlite"
    sqlite_path: str = "database/analyst.db"
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = ""
    mysql_password: str = ""
    mysql_database: str = ""
    @classmethod
    def from_env(cls) -> "ConnectionConfig":
        return cls(
            db_type=Config.DB_TYPE if Config.DB_TYPE in {"sqlite", "mysql"} else "sqlite",
            sqlite_path=Config.SQLITE_PATH,
            mysql_host=Config.MYSQL_HOST,
            mysql_port=Config.MYSQL_PORT,
            mysql_user=Config.MYSQL_USER,
            mysql_password=Config.MYSQL_PASSWORD,
            mysql_database=Config.MYSQL_DATABASE,
        )
_current = ConnectionConfig.from_env()
def get_connection_config() -> ConnectionConfig:
    with _lock:
        return ConnectionConfig(**_current.__dict__)
def set_connection_config(config: ConnectionConfig) -> None:
    global _current
    if config.db_type not in {"sqlite", "mysql"}:
        raise DatabaseError("Database type must be sqlite or mysql.")
    # Prove the new target works before swapping the live configuration.
    probe = _connect(config)
    try:
        _fetch_one(probe, config.db_type, "SELECT 1 AS ok")
    finally:
        probe.close()
    with _lock:
        _current = config
def connect(config: ConnectionConfig | None = None):
    """Open a new connection. Callers close it."""
    return _connect(config or get_connection_config())
def _connect(config: ConnectionConfig):
    if config.db_type == "sqlite":
        path = resolve_sqlite_path(config.sqlite_path)
        try:
            connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Could not open SQLite database: {exc}") from exc
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only = ON")
        return connection
    if config.db_type == "mysql":
        if not config.mysql_database or not config.mysql_user:
            raise DatabaseError("MySQL requires a user and a database name.")
        try:
            import pymysql
        except ImportError as exc:
            raise DatabaseError("PyMySQL is not installed.") from exc
        try:
            return pymysql.connect(
                host=config.mysql_host or "localhost",
                port=int(config.mysql_port or 3306),
                user=config.mysql_user,
                password=config.mysql_password,
                database=config.mysql_database,
                connect_timeout=8,
                read_timeout=30,
                cursorclass=pymysql.cursors.Cursor,
                charset="utf8mb4",
            )
        except Exception as exc:
            raise DatabaseError(f"Could not connect to MySQL: {exc}") from exc
    raise DatabaseError("Database type must be sqlite or mysql.")
def _fetch_one(connection, db_type: str, sql: str):
    cursor = connection.cursor()
    try:
        cursor.execute(sql)
        return cursor.fetchone()
    finally:
        cursor.close()
def _quote(name: str, db_type: str) -> str:
    if db_type == "mysql":
        return "`" + name.replace("`", "``") + "`"
    return '"' + name.replace('"', '""') + '"'
def initialize_sqlite(path: str | None = None, force: bool = False) -> None:
    """Create the sample SQLite database when it is missing or empty."""
    target = resolve_sqlite_path(path or DEMO_SQLITE_PATH)
    demo_path = Path(DEMO_SQLITE_PATH).expanduser()
    if not demo_path.is_absolute():
        demo_path = BASE_DIR / demo_path
    if demo_path.is_symlink():
        raise DatabaseError("A symlink cannot be used as the demo database.")
    demo = resolve_sqlite_path(DEMO_SQLITE_PATH)
    if target != demo:
        raise DatabaseError("Only the designated demo database may be initialized or reset.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with _demo_lock:
        if target.exists() and not force:
            # Existing files are never implicitly seeded or modified.
            return
        if target.exists():
            if any(Path(str(target) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
                raise DatabaseError("Close other database connections before resetting the demo.")
            # A legacy demo has exactly the demo tables and completed_sales view.
            # Back up before replacing it, even when its shape matches the demo.
            backup = target.with_name(f"{target.name}.{uuid.uuid4().hex}.backup.sqlite3")
            source = sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)
            try:
                relations = source.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%'").fetchall()
                expected = {(name, "table") for name in DEMO_TABLES} | {("completed_sales", "view")}
                if set(relations) != expected:
                    raise DatabaseError("Existing database does not match the demo schema; reset refused.")
                destination = sqlite3.connect(backup)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
                logger.info("Backed up demo database to %s", backup)
            finally:
                source.close()
        # Build a complete replacement before touching the existing file.
        with tempfile.TemporaryDirectory(dir=target.parent) as directory:
            temporary = Path(directory) / "demo.sqlite3"
            connection = sqlite3.connect(temporary)
            try:
                connection.executescript((_PACKAGE_DIR / "schema.sql").read_text(encoding="utf-8"))
                connection.executescript((_PACKAGE_DIR / "sample_data.sql").read_text(encoding="utf-8"))
                connection.commit()
            finally:
                connection.close()
            temporary.replace(target)
        logger.info("Loaded sample sales data into %s", target)
def ensure_default_database() -> None:
    """Seed the configured SQLite file. MySQL is never auto-seeded."""
    config = get_connection_config()
    if config.db_type != "sqlite" or resolve_sqlite_path(config.sqlite_path) != resolve_sqlite_path(DEMO_SQLITE_PATH):
        return
    initialize_sqlite(DEMO_SQLITE_PATH)
def reset_sample_database() -> None:
    config = get_connection_config()
    if config.db_type != "sqlite" or resolve_sqlite_path(config.sqlite_path) != resolve_sqlite_path(DEMO_SQLITE_PATH):
        raise DatabaseError("Reset is only available for the designated demo database.")
    try:
        initialize_sqlite(DEMO_SQLITE_PATH, force=True)
    except (OSError, sqlite3.Error) as exc:
        raise DatabaseError(f"Could not reset demo database: {exc}") from exc
def database_status() -> dict[str, Any]:
    config = get_connection_config()
    label = config.mysql_database if config.db_type == "mysql" else config.sqlite_path
    try:
        connection = connect(config)
        try:
            _fetch_one(connection, config.db_type, "SELECT 1 AS ok")
        finally:
            connection.close()
        online = True
        error = ""
    except Exception as exc:
        online = False
        error = str(exc)
    return {
        "db_type": config.db_type,
        "label": label,
        "can_reset_demo": config.db_type == "sqlite" and resolve_sqlite_path(config.sqlite_path) == resolve_sqlite_path(DEMO_SQLITE_PATH),
        "online": online,
        "error": error,
        "mysql": {
            "host": config.mysql_host,
            "port": config.mysql_port,
            "user": config.mysql_user,
            "database": config.mysql_database,
        },
    }
def _list_relations(connection, db_type: str) -> list[dict[str, str]]:
    if db_type == "sqlite":
        cursor = connection.execute(
            """
            SELECT name, type
            FROM sqlite_master
            WHERE type IN ('table', 'view')
              AND name NOT LIKE 'sqlite_%'
            ORDER BY type, name
            """
        )
        return [{"name": row[0], "type": row[1]} for row in cursor.fetchall()]
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            SELECT TABLE_NAME, TABLE_TYPE
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
            ORDER BY TABLE_NAME
            """
        )
        return [{"name": name, "type": "view" if kind == "VIEW" else "table"}
                for name, kind in cursor.fetchall()]
    finally:
        cursor.close()


def _columns(connection, db_type: str, relation: str) -> list[dict[str, str]]:
    if db_type == "sqlite":
        cursor = connection.execute(f"PRAGMA table_info({_quote(relation, db_type)})")
        try:
            return [{"name": row[1], "type": row[2] or "UNKNOWN"} for row in cursor.fetchall()]
        finally:
            cursor.close()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            SELECT COLUMN_NAME, DATA_TYPE
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s
            ORDER BY ORDINAL_POSITION
            """,
            (relation,),
        )
        return [{"name": name, "type": dtype} for name, dtype in cursor.fetchall()]
    finally:
        cursor.close()
def _capped_count(connection, db_type: str, relation: str) -> str:
    quoted = _quote(relation, db_type)
    sql = f"SELECT COUNT(*) FROM (SELECT 1 AS x FROM {quoted} LIMIT {_COUNT_CAP}) AS capped"
    cursor = connection.cursor()
    try:
        cursor.execute(sql)
        count = int(cursor.fetchone()[0])
    finally:
        cursor.close()
    if count >= _COUNT_CAP:
        return f"more than {_COUNT_CAP - 1}"
    return str(count)
def _sample_rows(connection, db_type: str, relation: str, columns: list[str]) -> list[dict[str, Any]]:
    if not columns:
        return []
    quoted = _quote(relation, db_type)
    frame = pd.read_sql_query(f"SELECT * FROM {quoted} LIMIT 3", connection)
    from utils.helpers import frame_records
    return frame_records(frame, limit=3)
def inspect_schema(config: ConnectionConfig | None = None) -> dict[str, Any]:
    """Return relations, columns, counts, and a prompt-ready schema description."""
    active = config or get_connection_config()
    try:
        connection = connect(active)
    except Exception as exc:
        raise DatabaseError(str(exc)) from exc
    try:
        relations = _list_relations(connection, active.db_type)
        truncated = len(relations) > _MAX_TABLES
        selected = relations[:_MAX_TABLES]
        described = []
        for relation in selected:
            columns = _columns(connection, active.db_type, relation["name"])
            column_note = ""
            if len(columns) > _MAX_COLUMNS:
                column_note = f" ({len(columns) - _MAX_COLUMNS} more columns hidden)"
                columns = columns[:_MAX_COLUMNS]
            described.append(
                {
                    "name": relation["name"],
                    "type": relation["type"],
                    "row_count": _capped_count(connection, active.db_type, relation["name"]),
                    "columns": columns,
                    "column_note": column_note,
                    "sample_rows": _sample_rows(
                        connection,
                        active.db_type,
                        relation["name"],
                        [column["name"] for column in columns],
                    ),
                }
            )
    except Exception as exc:
        raise DatabaseError(f"Could not read the database schema: {exc}") from exc
    finally:
        connection.close()
    return {
        "db_type": active.db_type,
        "dialect": "MySQL" if active.db_type == "mysql" else "SQLite",
        "relations": described,
        "truncated": truncated,
        "prompt": render_schema_prompt(active.db_type, described, truncated),
        "is_demo": DEMO_TABLES.issubset({item["name"] for item in described}),
    }
def render_schema_prompt(db_type: str, relations: list[dict[str, Any]], truncated: bool) -> str:
    dialect = "MySQL" if db_type == "mysql" else "SQLite"
    lines = [
        f"Dialect: {dialect}.",
        "Use only the tables, views, and columns listed below. Do not invent names.",
    ]
    names = {item["name"] for item in relations}
    if "completed_sales" in names:
        lines.append(
            "Business definitions: completed_sales is the preferred source for revenue and profit. "
            "It already includes only status = 'completed'. "
            "revenue = quantity * unit_price * (1 - discount). "
            "profit = revenue - quantity * unit_cost. "
            "order_date is an ISO date (YYYY-MM-DD). "
            "Segments are Enterprise, SMB, and Consumer. "
            "Categories are Software, Hardware, and Services. "
            "Regions are North America, Europe, Asia Pacific, and Latin America. "
            "The sample history runs from 2025-01-01 through 2026-11-30."
        )
    if dialect == "SQLite":
        lines.append(
            "Date grouping: strftime('%Y-%m', order_date). "
            "Use ROUND(x, 2) for money. Do not use DATE_FORMAT, CONCAT, or backticks."
        )
    else:
        lines.append(
            "Date grouping: DATE_FORMAT(order_date, '%Y-%m'). "
            "Quote identifiers with backticks when needed. Do not use strftime."
        )
    if truncated:
        lines.append("Only the first 40 relations are shown.")
    lines.append("")
    for relation in relations:
        lines.append(
            f"{relation['type'].upper()} {relation['name']} ({relation['row_count']} rows){relation.get('column_note', '')}"
        )
        for column in relation["columns"]:
            lines.append(f"  - {column['name']} {column['type']}")
        samples = relation.get("sample_rows") or []
        if samples:
            headers = list(samples[0].keys())
            lines.append("  sample: " + " | ".join(headers))
            for row in samples:
                cells = []
                for header in headers:
                    text = "" if row.get(header) is None else str(row.get(header))
                    cells.append(text[:80])
                lines.append("  row: " + " | ".join(cells))
        lines.append("")
    return "\n".join(lines).strip()