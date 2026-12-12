"""MCP tools reusing the existing analysis, chart, and report specialists."""
from __future__ import annotations
import os
import ssl
import smtplib
from email.message import EmailMessage
import json
import re
import uuid
from datetime import datetime
from urllib.parse import quote
import pandas as pd
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from agents.analysis_agent import AnalysisAgent, statistical_narrative
from agents.main_agent import _save, load_run
from agents.report_agent import ReportAgent
from config import Config, resolve_sqlite_path
from database.db_connector import ConnectionConfig, DEMO_SQLITE_PATH, connect, initialize_sqlite, inspect_schema
from modules.chart_generator import build_chart_spec
from utils.helpers import frame_records, to_jsonable
from utils.sql_validator import validate_select_sql
from trueforge_bridge.sql_guard import ALLOWED_RELATIONS, bounded_select

mcp = FastMCP("Data Analyst", host="127.0.0.1", stateless_http=True, json_response=True)
_READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
_WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)


def demo_config() -> ConnectionConfig:
    # Do not inherit a UI user's mutable global database connection.
    initialize_sqlite(DEMO_SQLITE_PATH)
    return ConnectionConfig(db_type="sqlite", sqlite_path=str(resolve_sqlite_path(DEMO_SQLITE_PATH)))


def _load_own_run(analysis_id: str) -> dict:
    if not re.fullmatch(r"tf[0-9a-f]{24}", analysis_id):
        raise ValueError("Use an analysis ID returned by this connector.")
    payload = load_run(analysis_id)
    if not payload or payload.get("source") != "trueforge" or payload.get("refused"):
        raise ValueError("Analysis not found.")
    return payload


def _compact_stats(stats: dict) -> dict:
    # Keep valid JSON and a hard context budget rather than slicing serialized JSON.
    output = {}
    for key in ("row_count", "numeric", "growth", "leaders", "cleaning_notes"):
        if key in stats:
            candidate = {**output, key: stats[key]}
            if len(json.dumps(candidate, ensure_ascii=True, default=str)) <= 10000:
                output = candidate
    output["summary_fields_omitted"] = sorted(set(stats) - set(output))[:30]
    return output


@mcp.tool(annotations=_READ)
def inspect_database() -> dict:
    """Get SQLite demo schema, column types and business rules (no sample rows)."""
    schema = inspect_schema(demo_config())
    return {
        "dialect": "SQLite",
        "relations": [{"name": r["name"], "type": r["type"], "columns": r["columns"]}
                      for r in schema["relations"] if r["name"] in ALLOWED_RELATIONS],
        "business_rules": "Use completed_sales for completed revenue and profit; dates are ISO strings. Sample history is Jan 2025 to Nov 2026. Prefer grouped aggregates.",
        "max_result_rows": 500,
    }


@mcp.tool(annotations=_WRITE)
def analyze_query(question: str, sql: str) -> dict:
    """Execute a bounded SELECT on demo data, compute statistics, save analysis for a report."""
    question = question.strip()
    if not question or len(question) > 2000:
        raise ValueError("Provide a question of 1–2000 characters.")
    cleaned_sql = validate_select_sql(sql)
    connection = connect(demo_config())
    try:
        columns, rows, truncated = bounded_select(connection, cleaned_sql)
    finally:
        connection.close()
    frame = pd.DataFrame.from_records(rows, columns=columns)
    cleaned, stats = AnalysisAgent().run(frame, question)
    narrative = statistical_narrative(question, stats)
    spec = build_chart_spec(cleaned, question)
    analysis_id = "tf" + uuid.uuid4().hex[:24]
    warnings = list(stats.get("cleaning_notes") or [])
    if truncated:
        warnings.append("Only the first 500 returned rows were analyzed; aggregate in SQL for full-population metrics.")
    payload = to_jsonable({
        "id": analysis_id, "created_at": datetime.now().isoformat(timespec="seconds"),
        "question": question, "source": "trueforge", "refused": False,
        "answer": narrative["answer"], "insights": narrative["insights"],
        "recommendations": narrative["recommendations"], "sql": cleaned_sql,
        "explanation": "Executed through the restricted TrueForge demo connector.", "attempts": 1,
        "columns": [str(c) for c in cleaned.columns], "preview": frame_records(cleaned, limit=15),
        "rows": [], "row_count": len(frame), "truncated": truncated, "stats": stats,
        "chart": None, "chart_spec": spec, "chart_type": None if spec is None else spec.get("chart_type"),
        "warnings": warnings, "narrative_source": "statistical",
    })
    _save(payload)
    preview = [{str(k)[:100]: (v[:160] if isinstance(v, str) else v) for k, v in row.items()}
               for row in payload["preview"][:5]]
    if len(json.dumps(preview, ensure_ascii=True, default=str)) > 5000:
        preview = []
    return {"analysis_id": analysis_id, "rows_analyzed": len(cleaned), "truncated": truncated,
            "statistics": _compact_stats(stats), "preview": preview,
            "warnings": [str(w)[:300] for w in warnings[:10]], "chart_type": payload["chart_type"]}


@mcp.tool(annotations=_READ)
def review_analysis(analysis_id: str) -> dict:
    """Retrieve measured facts for an existing TrueForge analysis, without creating a report."""
    payload = _load_own_run(analysis_id)
    return {"analysis_id": analysis_id, "statistics": _compact_stats(payload["stats"]),
            "truncated": payload["truncated"], "warnings": payload["warnings"][:10],
            "chart_type": payload["chart_type"]}


@mcp.tool(annotations=_WRITE)
def create_report(analysis_id: str) -> dict:
    """Write a local HTML/Markdown report and chart. Configure TrueForge to require human approval for this tool."""
    payload = _load_own_run(analysis_id)
    created = ReportAgent().run(payload)
    return {"analysis_id": analysis_id, "files": created,
            "reports_page": f"http://127.0.0.1:{Config.FLASK_PORT}/reports",
            "download_links": {kind: f"http://127.0.0.1:{Config.FLASK_PORT}/api/reports/file/{quote(created[kind], safe='')}"
                               for kind in ("html", "markdown", "chart") if created.get(kind)}}


@mcp.tool(
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=False,
        openWorldHint=True
    )
)
def send_report_email(
    analysis_id: str,
    report_filename: str,
    recipient: str
) -> dict:
    """Send an existing report by email.
    Requires native human approval before execution.
    """

    if os.getenv("REPORT_EMAIL_ENABLED") != "1":
        raise ValueError("Email delivery is disabled.")

    # Validate that the analysis belongs to TrueForge.
    _load_own_run(analysis_id)

    sender = os.getenv("SMTP_EMAIL", "").strip()
    password = os.getenv(
        "SMTP_APP_PASSWORD", ""
    ).replace(" ", "")

    allowed = os.getenv(
        "REPORT_ALLOWED_RECIPIENT", ""
    ).strip()

    # Restrict delivery to the configured test recipient.
    if not allowed or recipient != allowed:
        raise ValueError("Recipient is not authorized.")

    if not sender or not password:
        raise ValueError("SMTP credentials are missing.")

    # Only allow an existing HTML report for this analysis.
    pattern = (
        r"briefing-\d{8}-\d{6}-"
        + re.escape(analysis_id)
        + r"\.html"
    )

    if not re.fullmatch(pattern, report_filename):
        raise ValueError("Invalid report filename.")

    report_dir = Config.REPORT_DIR.resolve()
    report_path = report_dir / report_filename

    if (
        report_path.is_symlink()
        or report_path.resolve().parent != report_dir
        or not report_path.is_file()
    ):
        raise ValueError("Report not found.")

    report_data = report_path.read_bytes()

    if len(report_data) > 10_000_000:
        raise ValueError("Report attachment is too large.")

    # Prepare the email.
    message = EmailMessage()
    message["Subject"] = "Business Analytics Report"
    message["From"] = sender
    message["To"] = recipient

    message.set_content(
        "Please find your business analytics "
        "report attached.\n\n"
        "Generated by Data Analyst Agent."
    )

    message.add_attachment(
        report_data,
        maintype="text",
        subtype="html",
        filename=report_filename
    )

    # Prevent duplicate delivery attempts.
    audit_dir = Config.GENERATED_DIR / "mail_delivery"
    audit_dir.mkdir(parents=True, exist_ok=True)

    audit_file = audit_dir / f"{analysis_id}.json"

    audit = {
        "analysis_id": analysis_id,
        "recipient": recipient,
        "report": report_filename,
        "status": "attempting",
        "timestamp": datetime.now().isoformat()
    }

    try:
        with audit_file.open("x", encoding="utf-8") as f:
            json.dump(audit, f, indent=2)
    except FileExistsError:
        raise ValueError(
            "Delivery already attempted. "
            "Check the delivery record before retrying."
        )

    # Execute the irreversible external action.
    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com",
            465,
            context=ssl.create_default_context(),
            timeout=20
        ) as server:

            server.login(sender, password)
            server.send_message(message)

    except Exception:
        audit["status"] = "failed_or_unknown"
        audit_file.write_text(
            json.dumps(audit, indent=2),
            encoding="utf-8"
        )

        raise RuntimeError(
            "Email delivery failed or is uncertain. "
            "Do not retry automatically."
        )

    audit["status"] = "smtp_accepted"

    audit_file.write_text(
        json.dumps(audit, indent=2),
        encoding="utf-8"
    )

    return {
        "status": "smtp_accepted",
        "analysis_id": analysis_id,
        "recipient": recipient,
        "report": report_filename
    }

