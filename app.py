"""Flask entry point for the AI Data Analyst."""
from __future__ import annotations
import logging
from flask import Flask, jsonify
from config import Config
from database.db_connection import database_status, ensure_default_database
from routes import register_blueprints
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
def create_app() -> Flask:
    """Build the app, seed the local SQLite demo, and expose the blueprints."""
    for directory in (Config.CHART_DIR, Config.REPORT_DIR, Config.RUN_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    ensure_default_database()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = Config.SECRET_KEY
    app.config["MAX_CONTENT_LENGTH"] = 1_000_000
    register_blueprints(app)
    @app.get("/api/health")
    def health():
        status = database_status()
        return jsonify(
            {
                "ok": status["online"],
                "gemini_configured": bool(Config.GEMINI_API_KEY),
                "model": Config.GEMINI_MODEL,
                "database": status,
            }
        )
    return app
app = create_app()
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=Config.FLASK_PORT, debug=Config.FLASK_DEBUG)