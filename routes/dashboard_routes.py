"""Overview metrics for the connected database."""
from __future__ import annotations
import logging
import pandas as pd
from flask import Blueprint, jsonify, render_template
from database.db_connection import DatabaseError, connect, inspect_schema
from utils.helpers import frame_records, num
logger = logging.getLogger(__name__)
dashboard_bp = Blueprint("dashboard", __name__)
@dashboard_bp.get("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")
@dashboard_bp.get("/api/dashboard")
def dashboard_data():
    try:
        schema = inspect_schema()
    except DatabaseError as exc:
        return jsonify({"error": str(exc)}), 400
    names = {relation["name"] for relation in schema["relations"]}
    if "completed_sales" in names:
        try:
            return jsonify(_demo_dashboard(schema["dialect"]))
        except Exception as exc:
            logger.exception("Demo dashboard query failed")
            return jsonify({"error": f"Could not summarize the sample sales data: {exc}"}), 500
    return jsonify(
        {
            "mode": "generic",
            "dialect": schema["dialect"],
            "kpis": [
                {"label": "Relations", "value": str(len(schema["relations"])), "detail": schema["dialect"]},
            ],
            "relations": schema["relations"],
            "monthly": [],
            "categories": [],
            "segments": [],
        }
    )
def _read(sql: str) -> pd.DataFrame:
    connection = connect()
    try:
        return pd.read_sql_query(sql, connection)
    finally:
        connection.close()
def _demo_dashboard(dialect: str) -> dict:
    month_expr = (
        "strftime('%Y-%m', order_date)"
        if dialect == "SQLite"
        else "DATE_FORMAT(order_date, '%Y-%m')"
    )
    totals = _read(
        """
        SELECT
            ROUND(SUM(revenue), 2) AS revenue,
            ROUND(SUM(profit), 2) AS profit,
            COUNT(DISTINCT order_id) AS orders,
            COUNT(DISTINCT customer_id) AS customers,
            ROUND(SUM(CASE WHEN order_date >= '2025-01-01' AND order_date < '2025-12-01' THEN revenue END), 2) AS revenue_2025,
            ROUND(SUM(CASE WHEN order_date >= '2026-01-01' AND order_date < '2026-12-01' THEN revenue END), 2) AS revenue_2026
        FROM completed_sales
        """
    ).iloc[0]
    revenue = float(totals["revenue"] or 0)
    orders = int(totals["orders"] or 0)
    revenue_2025 = float(totals["revenue_2025"] or 0)
    revenue_2026 = float(totals["revenue_2026"] or 0)
    yoy = None if revenue_2025 == 0 else num((revenue_2026 - revenue_2025) / abs(revenue_2025) * 100, 1)
    monthly = frame_records(
        _read(
            f"""
            SELECT {month_expr} AS month, ROUND(SUM(revenue), 2) AS revenue
            FROM completed_sales
            GROUP BY 1
            ORDER BY 1
            """
        ),
        limit=36,
    )
    categories = frame_records(
        _read(
            """
            SELECT category, ROUND(SUM(revenue), 2) AS revenue
            FROM completed_sales
            GROUP BY category
            ORDER BY revenue DESC
            """
        )
    )
    segments = frame_records(
        _read(
            """
            SELECT segment, ROUND(SUM(revenue), 2) AS revenue
            FROM completed_sales
            GROUP BY segment
            ORDER BY revenue DESC
            """
        )
    )
    return {
        "mode": "demo",
        "dialect": dialect,
        "kpis": [
            {"label": "Completed revenue", "value": revenue, "detail": "All sample history", "format": "money"},
            {"label": "Completed profit", "value": float(totals["profit"] or 0), "detail": "After unit cost", "format": "money"},
            {"label": "Jan–Nov 2026 vs 2025", "value": yoy, "detail": "Revenue change, same months", "format": "percent"},
            {"label": "Average order value", "value": num(revenue / orders, 2) if orders else None, "detail": f"{orders} completed orders", "format": "money"},
            {"label": "Buying customers", "value": int(totals["customers"] or 0), "detail": "With a completed order", "format": "number"},
        ],
        "monthly": monthly,
        "categories": categories,
        "segments": segments,
        "relations": [],
    }