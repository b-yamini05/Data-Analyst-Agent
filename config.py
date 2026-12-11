"""Application configuration loaded from the environment and `.env`."""
from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip()
def _env_int(name: str, default: int) -> int:
    raw = _env(name, str(default))
    try:
        return int(raw)
    except ValueError:
        return default
class Config:
    """Runtime settings. Database credentials can be overridden from the UI."""
    SECRET_KEY = _env("FLASK_SECRET_KEY", "dev-only-change-me")
    GEMINI_API_KEY = _env("GEMINI_API_KEY")
    GEMINI_MODEL = _env("GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite"
    DB_TYPE = _env("DB_TYPE", "sqlite").lower() or "sqlite"
    SQLITE_PATH = _env("SQLITE_PATH", "database/analyst.db")
    MYSQL_HOST = _env("MYSQL_HOST", "localhost") or "localhost"
    MYSQL_PORT = _env_int("MYSQL_PORT", 3306)
    MYSQL_USER = _env("MYSQL_USER")
    MYSQL_PASSWORD = _env("MYSQL_PASSWORD")
    MYSQL_DATABASE = _env("MYSQL_DATABASE")
    MAX_QUERY_ROWS = max(1, _env_int("MAX_QUERY_ROWS", 5000))
    FLASK_DEBUG = _env("FLASK_DEBUG", "0") == "1"
    FLASK_PORT = _env_int("FLASK_PORT", 5000)
    GENERATED_DIR = BASE_DIR / "generated"
    CHART_DIR = GENERATED_DIR / "charts"
    REPORT_DIR = GENERATED_DIR / "reports"
    RUN_DIR = GENERATED_DIR / "runs"
def resolve_sqlite_path(path: str) -> Path:
    """Resolve a SQLite path relative to the project root."""
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = BASE_DIR / candidate
    return candidate.resolve()