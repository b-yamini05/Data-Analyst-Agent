"""Regression tests for critical bugs; no Gemini API key or live MySQL required."""
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock
import pandas as pd
import pytest
from flask import Flask
from database import db_connector as db
from modules.chart_generator import _reduce_categories, build_chart_spec
from modules.data_analyzer import clean_frame
from routes.chat_route import chat_bp


def test_sqlite_schema_and_read_only(tmp_path):
    path = tmp_path / "business.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE "odd table" ("item name" TEXT, revenue REAL)')
        conn.execute('INSERT INTO "odd table" VALUES (?, ?)', ("A", 10))
    cfg = db.ConnectionConfig(sqlite_path=str(path))
    schema = db.inspect_schema(cfg)
    assert schema["relations"][0]["columns"] == [{"name": "item name", "type": "TEXT"}, {"name": "revenue", "type": "REAL"}]
    conn = db.connect(cfg)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute('DELETE FROM "odd table"')
    finally:
        conn.close()


def test_mysql_metadata_uses_correct_queries():
    conn = MagicMock()
    cursor = conn.cursor.return_value
    cursor.fetchall.return_value = [("sales", "BASE TABLE"), ("summary", "VIEW")]
    assert db._list_relations(conn, "mysql") == [{"name": "sales", "type": "table"}, {"name": "summary", "type": "view"}]
    assert "information_schema.TABLES" in cursor.execute.call_args.args[0]
    cursor.fetchall.return_value = [("amount", "decimal")]
    assert db._columns(conn, "mysql", "sales") == [{"name": "amount", "type": "decimal"}]
    assert cursor.execute.call_args.args[1] == ("sales",)


def test_reset_refuses_custom_database(tmp_path, monkeypatch):
    path = tmp_path / "business.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE business (amount INTEGER)")
        conn.execute("INSERT INTO business VALUES (42)")
    monkeypatch.setattr(db, "DEMO_SQLITE_PATH", str(tmp_path / "demo.sqlite"))
    monkeypatch.setattr(db, "_current", db.ConnectionConfig(sqlite_path=str(path)))
    with pytest.raises(db.DatabaseError):
        db.reset_sample_database()
    with pytest.raises(db.DatabaseError):
        db.initialize_sqlite(str(path), force=True)
    db.ensure_default_database()
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT amount FROM business").fetchone() == (42,)
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() == [("business",)]


def test_demo_reset_creates_backup(tmp_path, monkeypatch):
    path = tmp_path / "demo.sqlite"
    monkeypatch.setattr(db, "DEMO_SQLITE_PATH", str(path))
    monkeypatch.setattr(db, "_current", db.ConnectionConfig(sqlite_path=str(path)))
    db.ensure_default_database()
    assert db.inspect_schema()["is_demo"]
    db.reset_sample_database()
    assert len(list(tmp_path.glob("*.backup.sqlite3"))) == 1
    assert db.inspect_schema()["is_demo"]


def test_reset_requires_confirmation_and_bad_json_returns_400():
    app = Flask(__name__)
    app.register_blueprint(chat_bp)
    client = app.test_client()
    assert client.post("/api/database/reset", json={}).status_code == 400
    assert client.post("/api/database/reset", json={"confirm": True}, environ_overrides={"REMOTE_ADDR": "192.0.2.10"}).status_code == 403
    assert client.post("/api/chat", json=[1]).status_code == 400
    assert client.post("/api/chat", json={"question": 123}).status_code == 400
    assert client.post("/api/database", json=[1]).status_code == 400


def test_chart_top_categories_and_other():
    frame = pd.DataFrame({"category": [f"C{i}" for i in range(20)], "revenue": range(1, 21)})
    result = _reduce_categories(frame, "category", ["revenue"], limit=12)
    assert len(result) == 13
    assert result.iloc[-1]["category"] == "Other"
    assert result["revenue"].sum() == frame["revenue"].sum()


@pytest.mark.parametrize("values", [[-1, 2], [0, 0]])
def test_unsafe_donut_falls_back(values):
    frame = pd.DataFrame({"category": ["A", "B"], "profit": values})
    assert build_chart_spec(frame, "profit share")["chart_type"] != "donut"


def test_duplicate_rows_remain():
    frame = pd.DataFrame({"category": ["Hardware", "Hardware"], "revenue": [500, 500]})
    cleaned, _ = clean_frame(frame)
    assert len(cleaned) == 2
    assert cleaned["revenue"].sum() == 1000


def test_frontend_scripts_exist():
    root = Path(__file__).resolve().parents[1]
    for name in ("chat", "dashboard", "reports"):
        assert (root / "static" / "js" / f"{name}.js").stat().st_size > 0
