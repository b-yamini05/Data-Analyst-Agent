"""List and download briefings written by the report agent."""
from __future__ import annotations
from pathlib import Path
from flask import Blueprint, abort, jsonify, render_template, request, send_file
from agents.main_agent import MainAgent, list_reports
from config import Config
report_bp = Blueprint("reports", __name__)
_ALLOWED = {".html", ".md", ".png"}
@report_bp.get("/reports")
def reports_page():
    return render_template("reports.html")
@report_bp.get("/api/reports")
def report_index():
    return jsonify({"reports": list_reports()})
@report_bp.post("/api/reports")
def create_report():
    body = request.get_json(silent=True) or {}
    analysis_id = str(body.get("analysis_id") or "")
    try:
        created = MainAgent().report(analysis_id)
    except KeyError:
        return jsonify({"error": "That analysis is no longer available. Ask the question again."}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Could not write the report: {exc}"}), 500
    return jsonify(
        {
            **created,
            "html_url": f"/api/reports/file/{created['html']}",
            "markdown_url": f"/api/reports/file/{created['markdown']}",
            "chart_url": f"/api/reports/file/{created['chart']}" if created.get("chart") else "",
        }
    )
@report_bp.get("/api/reports/file/<path:name>")
def download_report(name: str):
    path = _resolve(name)
    return send_file(path, as_attachment=True, download_name=path.name)
def _resolve(name: str) -> Path:
    filename = Path(name).name
    if filename != name or Path(filename).suffix.lower() not in _ALLOWED:
        abort(404)
    path = (Config.REPORT_DIR / filename).resolve()
    if path.parent != Config.REPORT_DIR.resolve() or not path.is_file():
        abort(404)
    return path