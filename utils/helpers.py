"""Shared helpers for JSON, previews, and filenames."""
from __future__ import annotations
import math
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any
import numpy as np
import pandas as pd
SAMPLE_QUESTIONS = [
    "What was total revenue by product category in 2026?",
    "Which customer segment grew the most from 2025 to 2026?",
    "Show the monthly revenue trend from January 2025 through November 2026.",
    "Which five products generated the most profit in 2026?",
    "Which region has the highest average order value?",
    "How did hardware revenue change year over year, comparing January through November?",
]
def num(value: Any, digits: int = 4) -> float | None:
    """Convert a scalar to a rounded float, or None when it is missing."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        if math.isnan(value) or math.isinf(value):
            return None
        return round(value, digits)
    if isinstance(value, (np.integer, int)):
        return float(value) if digits else int(value)
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        converted = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(converted) or math.isinf(converted):
        return None
    return round(converted, digits)
def to_jsonable(value: Any) -> Any:
    """Recursively convert numpy/pandas values into JSON-safe Python objects."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, (datetime, date, pd.Timestamp)):
        if pd.isna(value):
            return None
        return value.isoformat()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return num(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, Decimal):
        return num(value)
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return [to_jsonable(item) for item in value.tolist()]
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value
def frame_records(frame: pd.DataFrame, limit: int = 25) -> list[dict[str, Any]]:
    """Serialize the top of a DataFrame without NaN or timestamps."""
    if frame is None or frame.empty:
        return []
    preview = frame.head(limit).copy()
    for column in preview.columns:
        if pd.api.types.is_datetime64_any_dtype(preview[column]):
            preview[column] = preview[column].dt.strftime("%Y-%m-%d")
    payload = preview.to_json(orient="records", date_format="iso")
    import json
    return json.loads(payload)
def truncate(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-._")
    return cleaned or "report"
def markdown_table(columns: list[str], rows: list[dict[str, Any]], limit: int = 15) -> str:
    if not columns or not rows:
        return "_No rows._"
    header = "| " + " | ".join(str(column) for column in columns) + " |"
    rule = "| " + " | ".join("---" for _ in columns) + " |"
    body = []
    for row in rows[:limit]:
        cells = []
        for column in columns:
            cell = row.get(column, "")
            if cell is None:
                cell = ""
            text = str(cell).replace("|", "\\|").replace("\n", " ")
            cells.append(text)
        body.append("| " + " | ".join(cells) + " |")
    extra = ""
    if len(rows) > limit:
        extra = f"\n\n_Showing {limit} of {len(rows)} rows._"
    return "\n".join([header, rule, *body]) + extra
def currency_prefix(column: str) -> str:
    name = column.lower()
    if any(token in name for token in ("revenue", "profit", "sales", "amount", "price", "cost", "aov")):
        return "$"
    return ""