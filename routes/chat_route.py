"""Chat, schema, and database-connection endpoints."""
from __future__ import annotations
import logging
import ipaddress
from flask import Blueprint, jsonify, render_template, request
from agents.main_agent import MainAgent
from agents.sql_agent import SQLAgentError
from database.db_connector import (
    ConnectionConfig,
    DatabaseError,
    database_status,
    get_connection_config,
    initialize_sqlite,
    inspect_schema,
    reset_sample_database,
    set_connection_config,
)
from utils.ai_helper import AIError, AIUnavailable
from utils.helpers import SAMPLE_QUESTIONS
logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)
@chat_bp.get("/")
def index():
    return render_template("index.html")
@chat_bp.get("/chat")
def chat_page():
    return render_template("chat.html", sample_questions=SAMPLE_QUESTIONS)
@chat_bp.get("/api/schema")
def schema():
    try:
        described = inspect_schema()
    except DatabaseError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(
        {
            "db_type": described["db_type"],
            "dialect": described["dialect"],
            "is_demo": described["is_demo"],
            "truncated": described["truncated"],
            "relations": described["relations"],
            "status": database_status(),
        }
    )
@chat_bp.post("/api/database")
def switch_database():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Expected a JSON object."}), 400
    db_type = str(body.get("db_type") or "").lower()
    current = get_connection_config()
    if db_type == "sqlite":
        config = ConnectionConfig(
            db_type="sqlite",
            sqlite_path=str(body.get("sqlite_path") or current.sqlite_path or "database/analyst.db"),
            mysql_host=current.mysql_host,
            mysql_port=current.mysql_port,
            mysql_user=current.mysql_user,
            mysql_password=current.mysql_password,
            mysql_database=current.mysql_database,
        )
        if body.get("initialize"):
            try:
                initialize_sqlite(config.sqlite_path)
            except Exception as exc:
                return jsonify({"error": f"Could not create the sample database: {exc}"}), 400
    elif db_type == "mysql":
        try:
            port = int(body.get("port") or current.mysql_port or 3306)
        except (TypeError, ValueError):
            return jsonify({"error": "MySQL port must be a number."}), 400
        config = ConnectionConfig(
            db_type="mysql",
            sqlite_path=current.sqlite_path,
            mysql_host=str(body.get("host") or "localhost"),
            mysql_port=port,
            mysql_user=str(body.get("user") or ""),
            mysql_password=str(body.get("password") or ""),
            mysql_database=str(body.get("database") or ""),
        )
    else:
        return jsonify({"error": "Choose sqlite or mysql."}), 400
    try:
        described = inspect_schema(config)
        set_connection_config(config)
    except DatabaseError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(
        {
            "status": database_status(),
            "dialect": described["dialect"],
            "is_demo": described["is_demo"],
            "relations": described["relations"],
        }
    )
@chat_bp.post("/api/database/reset")
def reset_database():
    try:
        local_request = ipaddress.ip_address(request.remote_addr or "").is_loopback
    except ValueError:
        local_request = False
    if not local_request:
        return jsonify({"error": "Demo reset is restricted to local requests."}), 403
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("confirm") is not True:
        return jsonify({"error": "Explicit confirmation is required to reset the demo."}), 400
    try:
        reset_sample_database()
        described = inspect_schema()
    except DatabaseError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"status": database_status(), "relations": described["relations"], "is_demo": True})
@chat_bp.post("/api/chat")
def ask():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("question"), str):
        return jsonify({"error": "Expected a JSON object with a string question."}), 400
    question = body["question"]
    history = _clean_history(body.get("history"))
    try:
        payload = MainAgent().answer(question, history)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except AIUnavailable as exc:
        return jsonify({"error": str(exc)}), 400
    except (AIError, SQLAgentError, DatabaseError) as exc:
        response = {"error": str(exc)}
        if getattr(exc, "sql", None):
            response["sql"] = exc.sql
        return jsonify(response), 422
    except Exception:
        logger.exception("Chat request failed")
        return jsonify({"error": "The analyst hit an unexpected error. Check the server log."}), 500
    return jsonify(payload)
def _clean_history(raw) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw[-6:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        if role not in {"user", "assistant"}:
            continue
        content = str(item.get("content") or "").strip()[:500]
        if content:
            cleaned.append({"role": role, "content": content})
    return cleaned