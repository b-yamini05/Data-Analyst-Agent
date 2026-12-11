"""Choose a chart and render it with Plotly and Matplotlib."""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any
import pandas as pd
from modules.data_analyzer import _agg_method, _category_column, _date_column, metric_columns
from utils.helpers import currency_prefix, frame_records, truncate
PALETTE = ["#0f766e", "#c4843c", "#1d4e89", "#b4534a", "#3d6b8c", "#6b5b4b", "#2f6f4e", "#8a5a2b"]
_TREND_WORDS = ("trend", "over time", "monthly", "weekly", "daily", "growth", "history")
_SHARE_WORDS = ("share", "proportion", "mix", "breakdown", "composition", "percentage of", "split of")
_SCATTER_WORDS = ("correlat", "scatter", "relationship between")
def _question_has(question: str, words: tuple[str, ...]) -> bool:
    text = question.lower()
    return any(word in text for word in words)
def _reduce_categories(frame: pd.DataFrame, category: Any, metrics: list[Any], limit: int = 12) -> pd.DataFrame:
    methods = {column: _agg_method(column) for column in metrics}
    grouped = frame.groupby(category, dropna=False)[metrics].agg(methods).reset_index()
    lead = metrics[0]
    grouped = grouped.sort_values(lead, ascending=False)
    if len(grouped) <= limit:
        return grouped
    head = grouped.head(limit).copy()
    rest = grouped.iloc[limit:]
    other: dict[str, Any] = {category: "Other"}
    for column in metrics:
        if methods[column] == "sum":
            other[column] = rest[column].sum(min_count=1)
        else:
            other[column] = rest[column].mean()
    return pd.concat([head, pd.DataFrame([other])], ignore_index=True)
def build_chart_spec(frame: pd.DataFrame, question: str) -> dict[str, Any] | None:
    """Pick a chart type from the question and the shape of the result."""
    if frame is None or frame.empty:
        return None
    metrics = metric_columns(frame)[:3]
    if not metrics:
        return None
    date_column = _date_column(frame)
    category = _category_column(frame, date_column)
    title = truncate(question, 90)
    if len(frame) == 1 and category is None and date_column is None and len(metric_columns(frame)) >= 2:
        records = [
            {"metric": str(column), "value": frame.iloc[0][column]}
            for column in metric_columns(frame)[:8]
        ]
        return {
            "chart_type": "bar",
            "title": title,
            "x": "metric",
            "y": ["value"],
            "records": frame_records(pd.DataFrame(records), limit=8),
            "prefixes": {"value": ""},
        }
    if (
        len(metrics) >= 2
        and category is None
        and date_column is None
        and _question_has(question, _SCATTER_WORDS)
    ):
        points = frame[[metrics[0], metrics[1]]].dropna().head(400)
        return _spec("scatter", title, str(metrics[0]), [str(metrics[1])], points)
    share = _question_has(question, _SHARE_WORDS)
    unique_categories = int(frame[category].nunique(dropna=True)) if category is not None else 0
    trend = _question_has(question, _TREND_WORDS)
    if (
        date_column is not None
        and category is not None
        and trend
        and 1 < unique_categories <= 6
    ):
        working = frame.dropna(subset=[date_column, category]).copy()
        if not working.empty:
            working["_x"] = working[date_column].dt.strftime("%Y-%m")
            metric = metrics[0]
            pivot = (
                working.pivot_table(index="_x", columns=category, values=metric, aggfunc=_agg_method(metric))
                .reset_index()
            )
            pivot.columns = [str(column) for column in pivot.columns]
            y_names = [column for column in pivot.columns if column != "_x"]
            return _spec("line", title, "_x", y_names, pivot)
    if share and category is not None and unique_categories <= 8:
        reduced = _reduce_categories(frame, category, [metrics[0]], limit=8)
        values = reduced[metrics[0]].dropna()
        if _agg_method(metrics[0]) == "sum" and not values.empty and (values >= 0).all() and values.sum() > 0:
            return _spec("donut", title, str(category), [str(metrics[0])], reduced)
    if date_column is not None and (trend or category is None):
        working = frame.dropna(subset=[date_column]).copy()
        if working.empty:
            return None
        working["_x"] = working[date_column].dt.strftime("%Y-%m")
        methods = {column: _agg_method(column) for column in metrics}
        reduced = working.groupby("_x", as_index=False)[metrics].agg(methods).sort_values("_x")
        return _spec("line", title, "_x", [str(column) for column in metrics], reduced)
    if category is not None:
        unique = unique_categories
        labels = frame[category].dropna().astype(str)
        long_labels = bool(len(labels) and labels.str.len().mean() > 14)
        chart_type = "hbar" if unique > 8 or long_labels else "bar"
        reduced = _reduce_categories(frame, category, metrics, limit=12)
        return _spec(chart_type, title, str(category), [str(column) for column in metrics], reduced)
    if len(metrics) >= 2:
        points = frame[[metrics[0], metrics[1]]].dropna().head(400)
        if points.empty:
            return None
        return _spec("scatter", title, str(metrics[0]), [str(metrics[1])], points)
    return None
def _spec(chart_type: str, title: str, x: str, y: list[str], frame: pd.DataFrame) -> dict[str, Any] | None:
    if frame.empty:
        return None
    display_x = "month" if x == "_x" else x
    renamed = frame.rename(columns={"_x": "month"}) if x == "_x" else frame
    return {
        "chart_type": chart_type,
        "title": title,
        "x": display_x,
        "y": y,
        "records": frame_records(renamed, limit=400),
        "prefixes": {column: currency_prefix(column) for column in y},
    }
def plotly_figure(spec: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a Plotly figure dict the browser can pass to Plotly.newPlot."""
    if not spec or not spec.get("records"):
        return None
    import plotly.graph_objects as go
    records = spec["records"]
    chart_type = spec["chart_type"]
    x_name = spec["x"]
    y_names = spec["y"]
    figure = go.Figure()
    if chart_type == "donut":
        figure.add_trace(
            go.Pie(
                labels=[row.get(x_name) for row in records],
                values=[row.get(y_names[0]) for row in records],
                hole=0.58,
                textinfo="label+percent",
                marker={"colors": PALETTE},
            )
        )
    elif chart_type == "scatter":
        figure.add_trace(
            go.Scatter(
                x=[row.get(x_name) for row in records],
                y=[row.get(y_names[0]) for row in records],
                mode="markers",
                marker={"size": 10, "color": PALETTE[0]},
                name=y_names[0],
            )
        )
    else:
        orientation = "h" if chart_type == "hbar" else "v"
        ordered = list(reversed(records)) if chart_type == "hbar" else records
        for index, y_name in enumerate(y_names):
            trace_kwargs = {
                "name": y_name,
                "marker": {"color": PALETTE[index % len(PALETTE)]},
            }
            if chart_type == "line":
                figure.add_trace(
                    go.Scatter(
                        x=[row.get(x_name) for row in ordered],
                        y=[row.get(y_name) for row in ordered],
                        mode="lines+markers",
                        line={"width": 2.4, "color": PALETTE[index % len(PALETTE)]},
                        name=y_name,
                    )
                )
            else:
                figure.add_trace(
                    go.Bar(
                        x=[row.get(y_name) for row in ordered] if orientation == "h" else [row.get(x_name) for row in ordered],
                        y=[row.get(x_name) for row in ordered] if orientation == "h" else [row.get(y_name) for row in ordered],
                        orientation=orientation,
                        **trace_kwargs,
                    )
                )
    prefix = ""
    if len(y_names) == 1:
        prefix = spec.get("prefixes", {}).get(y_names[0], "")
    figure.update_layout(
        title={"text": spec["title"], "font": {"size": 16}},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Outfit, Segoe UI, sans-serif", "color": "#e7eef6"},
        margin={"l": 64, "r": 20, "t": 56, "b": 48},
        colorway=PALETTE,
        barmode="group",
        legend={"orientation": "h", "y": -0.22},
        xaxis={"gridcolor": "#2a3544", "zeroline": False},
        yaxis={"gridcolor": "#2a3544", "zeroline": False, "tickprefix": prefix},
    )
    return json.loads(figure.to_json())
def save_matplotlib_chart(spec: dict[str, Any] | None, path: Path) -> Path | None:
    """Write a print-friendly PNG used by downloadable reports."""
    if not spec or not spec.get("records"):
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    records = spec["records"]
    chart_type = spec["chart_type"]
    x_name = spec["x"]
    y_names = spec["y"]
    path.parent.mkdir(parents=True, exist_ok=True)
    figure, axis = plt.subplots(figsize=(9.2, 4.8), dpi=140)
    figure.patch.set_facecolor("#f7f4ee")
    axis.set_facecolor("#f7f4ee")
    if chart_type == "donut":
        values = [row.get(y_names[0]) or 0 for row in records]
        labels = [str(row.get(x_name)) for row in records]
        wedges, _ = axis.pie(
            values,
            colors=PALETTE[: len(values)],
            startangle=90,
            wedgeprops={"width": 0.42, "edgecolor": "#f7f4ee"},
        )
        axis.legend(wedges, labels, loc="center left", bbox_to_anchor=(1, 0.5), frameon=False)
        axis.set_ylabel("")
    elif chart_type == "scatter":
        axis.scatter(
            [row.get(x_name) for row in records],
            [row.get(y_names[0]) for row in records],
            color=PALETTE[0],
            s=36,
        )
        axis.set_xlabel(x_name)
        axis.set_ylabel(y_names[0])
    elif chart_type == "line":
        for index, y_name in enumerate(y_names):
            axis.plot(
                [str(row.get(x_name)) for row in records],
                [row.get(y_name) for row in records],
                color=PALETTE[index % len(PALETTE)],
                marker="o",
                linewidth=2,
                label=y_name,
            )
        axis.tick_params(axis="x", rotation=45)
        if len(y_names) > 1:
            axis.legend(frameon=False)
    elif chart_type == "hbar":
        ordered = list(reversed(records))
        offset = 0.18
        positions = list(range(len(ordered)))
        for index, y_name in enumerate(y_names):
            shift = [(position + (index - (len(y_names) - 1) / 2) * offset) for position in positions]
            axis.barh(
                shift,
                [row.get(y_name) or 0 for row in ordered],
                height=0.16 if len(y_names) > 1 else 0.6,
                color=PALETTE[index % len(PALETTE)],
                label=y_name,
            )
        axis.set_yticks(positions)
        axis.set_yticklabels([str(row.get(x_name)) for row in ordered])
        if len(y_names) > 1:
            axis.legend(frameon=False)
    else:
        import numpy as np
        positions = np.arange(len(records))
        width = 0.8 / max(len(y_names), 1)
        for index, y_name in enumerate(y_names):
            axis.bar(
                positions + index * width,
                [row.get(y_name) or 0 for row in records],
                width=width,
                color=PALETTE[index % len(PALETTE)],
                label=y_name,
            )
        axis.set_xticks(positions + width * (len(y_names) - 1) / 2)
        axis.set_xticklabels([str(row.get(x_name)) for row in records], rotation=30, ha="right")
        if len(y_names) > 1:
            axis.legend(frameon=False)
    axis.set_title(spec["title"], loc="left", color="#1c2430", fontsize=12, pad=12)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.grid(axis="y" if chart_type != "hbar" else "x", color="#e4ddd0", linewidth=0.6)
    figure.tight_layout()
    figure.savefig(path, bbox_inches="tight")
    plt.close(figure)
    return path
