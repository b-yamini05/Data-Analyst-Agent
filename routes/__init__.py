"""Blueprint registration."""
from flask import Flask
from routes.chat_routes import chat_bp
from routes.dashboard_routes import dashboard_bp
from routes.report_routes import report_bp
def register_blueprints(app: Flask) -> None:
    app.register_blueprint(chat_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(report_bp)