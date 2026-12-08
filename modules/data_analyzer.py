"""Cleaning and summary statistics for query results."""
from __future__ import annotations
import itertools
import re
from typing import Any
import numpy as np
import pandas as pd
from utils.helpers import num
_DATE_TEXT = re.compile(
    r"(\d{4}[-/]\d{1,2}([-/.]\d{1,2})?)|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)",
    re.IGNORECASE,
)
_NUMBER_TEXT = re.compile(r"^[\$€£]?\s*-?\d[\d,]*(\.\d+)?\s*%?$")
_ID_COLUMN = re.compile(r"(^id$|_id$)", re.IGNORECASE)
_RATE_COLUMN = re.compile(
    r"avg|average|rate|margin|share|pct|percent|mean|aov|ratio",
    re.IGNORECASE,
)
_DATE_NAME = re.compile(r"date|month|period|week|year|time", re.IGNORECASE)
def _blank_to_null(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        return np.nan if stripped == "" else stripped
    return value
def _strip_number(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip().replace(",", "").replace("$", "").replace("€", "").replace("£", "")
    return text[:-1].strip() if text.endswith("%") else text
def metric_columns(frame: pd.DataFrame) -> list[Any]:
    columns = []
    for column in frame.columns:
        if pd.api.types.is_bool_dtype(frame[column]):
            continue
        if not pd.api.types.is_numeric_dtype(frame[column]):
            continue
        if _ID_COLUMN.search(str(column)):
            continue
        columns.append(column)
    return columns
def _looks_temporal(series: pd.Series) -> bool:
    non_null = series.dropna()
    if non_null.empty:
        return False
    if _DATE_NAME.search(str(series.name or "")):
        parsed = pd.to_datetime(non_null, errors="coerce")
        return float(parsed.notna().mean()) >= 0.7
    as_text = non_null.astype(str)
    hinted = as_text.str.contains(_DATE_TEXT)
    if float(hinted.mean()) < 0.6:
        return False
    parsed = pd.to_datetime(non_null, errors="coerce")
    return float(parsed.notna().mean()) >= 0.8
def _looks_numeric_text(series: pd.Series) -> bool:
    non_null = series.dropna()
    if non_null.empty:
        return False
    matches = non_null.astype(str).str.strip().map(lambda text: bool(_NUMBER_TEXT.match(text)))
    return float(matches.mean()) >= 0.85
def clean_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Parse dates and numbers, drop duplicate rows, and report missing values.
    Numeric gaps stay missing. Filling them with zero would change totals.
    """
    notes: list[str] = []
    cleaned = frame.copy()
    cleaned.columns = [str(column).strip() for column in cleaned.columns]
    before = len(cleaned)
    cleaned = cleaned.drop_duplicates().reset_index(drop=True)
    if len(cleaned) != before:
        notes.append(f"Removed {before - len(cleaned)} duplicate rows.")
    cleaned = cleaned.replace([np.inf, -np.inf], np.nan)
    for column in list(cleaned.columns):
        series = cleaned[column]
        if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
            continue
        cleaned[column] = series.map(_blank_to_null)
        if _looks_temporal(cleaned[column]):
            cleaned[column] = pd.to_datetime(cleaned[column], errors="coerce")
            notes.append(f"Parsed {column} as dates.")
            continue
        if _looks_numeric_text(cleaned[column]):
            cleaned[column] = pd.to_numeric(cleaned[column].map(_strip_number), errors="coerce")
            notes.append(f"Normalized {column} to numbers.")
    missing = cleaned.isna().sum()
    missing = missing[missing > 0]
    if len(missing):
        detail = ", ".join(f"{name} ({int(count)})" for name, count in missing.items())
        notes.append(f"Missing values were left empty so totals stay honest: {detail}.")
    return cleaned, notes
def _date_column(frame: pd.DataFrame) -> Any | None:
    for column in frame.columns:
        if pd.api.types.is_datetime64_any_dtype(frame[column]):
            return column
    return None
def _category_column(frame: pd.DataFrame, date_column: Any | None) -> Any | None:
    best = None
    best_unique = None
    for column in frame.columns:
        if column == date_column or pd.api.types.is_numeric_dtype(frame[column]):
            continue
        if pd.api.types.is_datetime64_any_dtype(frame[column]):
            continue
        unique = int(frame[column].nunique(dropna=True))
        if unique == 0 or unique > 40:
            continue
        if best is None or unique < best_unique:
            best = column
            best_unique = unique
    return best
def _preferred_metric(columns: list[Any]) -> Any | None:
    if not columns:
        return None
    for column in columns:
        if re.search(r"profit|revenue|sales|amount", str(column), re.IGNORECASE):
            return column
    return columns[0]
def _agg_method(column: Any) -> str:
    return "mean" if _RATE_COLUMN.search(str(column)) else "sum"
def _apply(series: pd.Series, method: str):
    if method == "mean":
        return series.mean()
    return series.sum(min_count=1)
def _pack_change(latest: float, previous: float) -> dict[str, float | None]:
    pct = None
    if previous not in (0, None) and previous != 0:
        pct = num((latest - previous) / abs(previous) * 100, 2)
    return {"latest": num(latest, 2), "previous": num(previous, 2), "pct_change": pct}

def _period_changes(frame: pd.DataFrame, date_column: Any, metrics: list[Any]) -> dict[str, Any] | None:
    working = frame.dropna(subset=[date_column]).copy()
    if working.empty or not metrics:
        return None
    working["_period"] = working[date_column].dt.to_period("M")
    grouped_rows = []
    for period, part in working.groupby("_period"):
        row: dict[str, Any] = {"period": period}
        for column in metrics[:6]:
            row[column] = _apply(part[column], _agg_method(column))
        grouped_rows.append(row)
    if len(grouped_rows) < 2:
        return None
    grouped = pd.DataFrame(grouped_rows).sort_values("period")
    latest = grouped.iloc[-1]
    previous = grouped.iloc[-2]
    changes = {
        str(column): _pack_change(latest[column], previous[column])
        for column in metrics[:6]
    }
    yoy = None
    latest_period = latest["period"]
    baseline_period = latest_period - 12
    baseline_rows = grouped[grouped["period"] == baseline_period]
    if len(baseline_rows):
        baseline = baseline_rows.iloc[0]
        yoy = {
            "latest_period": str(latest_period),
            "baseline_period": str(baseline_period),
            "metrics": {
                str(column): _pack_change(latest[column], baseline[column])
                for column in metrics[:6]
            },
        }
    return {
        "grain": "month",
        "latest_period": str(latest_period),
        "previous_period": str(previous["period"]),
        "metrics": changes,
        "year_over_year": yoy,
    }
def _leaders(frame: pd.DataFrame, category: Any, metric: Any) -> dict[str, Any] | None:
    method = _agg_method(metric)
    grouped = frame.groupby(category, dropna=False)[metric]
    grouped = grouped.mean() if method == "mean" else grouped.sum(min_count=1)
    grouped = grouped.dropna().sort_values(ascending=False)
    if grouped.empty:
        return None
    def pack(series: pd.Series) -> list[dict[str, Any]]:
        return [{"name": None if pd.isna(name) else str(name), "value": num(value, 2)} for name, value in series.items()]
    bottom = grouped.tail(5).sort_values() if len(grouped) > 5 else pd.Series(dtype=float)
    return {
        "dimension": str(category),
        "metric": str(metric),
        "aggregation": method,
        "top": pack(grouped.head(5)),
        "bottom": pack(bottom),
    }
def _numeric_summary(frame: pd.DataFrame, metrics: list[Any]) -> dict[str, Any]:
    summary = {}
    for column in metrics[:8]:
        series = frame[column].dropna()
        if series.empty:
            continue
        summary[str(column)] = {
            "count": int(series.shape[0]),
            "sum": num(series.sum(), 2) if _agg_method(column) == "sum" else None,
            "mean": num(series.mean(), 2),
            "min": num(series.min(), 2),
            "max": num(series.max(), 2),
            "std": num(series.std(ddof=0), 2) if len(series) > 1 else 0,
        }
    return summary
def _distributions(frame: pd.DataFrame, metrics: list[Any]) -> dict[str, Any]:
    distributions = {}
    for column in metrics[:6]:
        series = frame[column].dropna()
        if len(series) < 4:
            continue
        quantiles = np.nanpercentile(series.to_numpy(dtype=float), [25, 50, 75])
        distributions[str(column)] = {
            "p25": num(quantiles[0], 2),
            "p50": num(quantiles[1], 2),
            "p75": num(quantiles[2], 2),
        }
    return distributions
def _correlations(frame: pd.DataFrame, metrics: list[Any]) -> dict[str, float]:
    notable = {}
    usable = metrics[:6]
    for left, right in itertools.combinations(usable, 2):
        pair = frame[[left, right]].dropna()
        if len(pair) < 5:
            continue
        coefficient = float(np.corrcoef(pair[left].to_numpy(dtype=float), pair[right].to_numpy(dtype=float))[0, 1])
        if np.isfinite(coefficient) and abs(coefficient) >= 0.4:
            notable[f"{left} ~ {right}"] = num(coefficient, 3)
    return notable
def summarize(frame: pd.DataFrame) -> dict[str, Any]:
    """Compute the statistics the narrative step is allowed to cite."""
    if frame is None or frame.empty:
        return {
            "row_count": 0,
            "column_count": 0 if frame is None else int(len(frame.columns)),
            "columns": [] if frame is None else [{"name": str(column), "dtype": str(frame[column].dtype)} for column in frame.columns],
            "missing_values": {},
            "numeric": {},
            "growth": None,
            "leaders": None,
            "distributions": {},
            "correlations": {},
        }
    metrics = metric_columns(frame)
    date_column = _date_column(frame)
    category = _category_column(frame, date_column)
    metric = _preferred_metric(metrics)
    missing = {
        str(column): int(count)
        for column, count in frame.isna().sum().items()
        if int(count) > 0
    }
    return {
        "row_count": int(len(frame)),
        "column_count": int(len(frame.columns)),
        "columns": [{"name": str(column), "dtype": str(frame[column].dtype)} for column in frame.columns],
        "missing_values": missing,
        "numeric": _numeric_summary(frame, metrics),
        "growth": _period_changes(frame, date_column, metrics) if date_column is not None else None,
        "leaders": _leaders(frame, category, metric) if category is not None and metric is not None else None,
        "distributions": _distributions(frame, metrics),
        "correlations": _correlations(frame, metrics),
    }
