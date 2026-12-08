"""Markdown and self-contained HTML reports."""
from __future__ import annotations
import html
from datetime import datetime
from pathlib import Path
from typing import Any
from config import Config
from modules.chart_generator import save_matplotlib_chart
from utils.helpers import markdown_table
def _bullet_block(items: list[str]) -> str:
    if not items:
        return "_None._"
    return "\n".join(f"- {item}" for item in items)
def _html_list(items: list[str]) -> str:
    if not items:
        return "<p class=\"muted\">None.</p>"
    body = "".join(f"<li>{html.escape(item)}</li>" for item in items)
    return f"<ul>{body}</ul>"
def _stats_lines(stats: dict[str, Any]) -> list[str]:
    lines = [f"Rows analyzed: {stats.get('row_count', 0)}."]
    numeric = stats.get("numeric") or {}
    for name, summary in list(numeric.items())[:6]:
        pieces = []
        if summary.get("sum") is not None:
            pieces.append(f"sum {summary['sum']}")
        if summary.get("mean") is not None:
            pieces.append(f"mean {summary['mean']}")
        if summary.get("min") is not None and summary.get("max") is not None:
            pieces.append(f"range {summary['min']} to {summary['max']}")
        if pieces:
            lines.append(f"{name}: " + ", ".join(pieces) + ".")
    growth = stats.get("growth") or {}
    metrics = (growth or {}).get("metrics") or {}
    if growth and metrics:
        lines.append(
            f"Latest period {growth.get('latest_period')} versus {growth.get('previous_period')}:"
        )
        for name, change in metrics.items():
            lines.append(
                f"- {name}: {change.get('latest')} vs {change.get('previous')} ({change.get('pct_change')}%)."
            )
    leaders = stats.get("leaders") or {}
    if leaders and leaders.get("top"):
        top = ", ".join(f"{item['name']} ({item['value']})" for item in leaders["top"][:3])
        lines.append(f"Top {leaders.get('dimension')} by {leaders.get('metric')}: {top}.")
    return lines
def generate_report(payload: dict[str, Any], report_dir: Path | None = None) -> dict[str, str]:
    """Write Markdown and HTML reports for one completed analysis."""
    directory = report_dir or Config.REPORT_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stem = f"briefing-{stamp}-{payload['id']}"
    chart_path = directory / f"{stem}.png"
    spec = payload.get("chart_spec")
    image = save_matplotlib_chart(spec, chart_path)
    image_name = image.name if image else ""
    question = payload.get("question", "")
    answer = payload.get("answer", "")
    insights = payload.get("insights") or []
    recommendations = payload.get("recommendations") or []
    sql = payload.get("sql") or ""
    columns = payload.get("columns") or []
    rows = payload.get("preview") or []
    created = payload.get("created_at") or datetime.now().isoformat(timespec="seconds")
    summary_lines = _stats_lines(payload.get("stats") or {})
    markdown = "\n".join(
        [           
            f"# Analyst briefing",
            "",
            f"_Generated {created}_",
            "",
            "## Question",
            "",
            question,
            "",
            "## Answer",
            "",
            answer,
            "",
            "## Insights",
            "",
            _bullet_block(insights),
            "",
            "## Recommendations",
            "",
            _bullet_block(recommendations),
            "",
            "## Data summary",
            "",
            "\n".join(f"- {line}" if not line.startswith("-") else line for line in summary_lines),
            "",
            "## Chart",
            "",
            f"![{question}]({image_name})" if image_name else "_No chart was a fit for this result._",
            "",
            "## SQL",
            "",
            "```sql",
            sql,
            "```",
            "",
            "## Result preview",
            "",
            markdown_table(columns, rows),
            "",
        ]
    )
    md_path = directory / f"{stem}.md"
    md_path.write_text(markdown, encoding="utf-8")
    image_html = ""
    if image is not None:
        import base64
        encoded = base64.b64encode(image.read_bytes()).decode("ascii")
        image_html = f'<img alt="Chart" src="data:image/png;base64,{encoded}"/>'
    summary_html = "".join(f"<li>{html.escape(line)}</li>" for line in summary_lines)
    preview_html = _preview_table(columns, rows)
    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>Analyst briefing</title>
  <style>
    body {{ margin: 0; background: #f4f0e8; color: #1c2430; font: 16px/1.55 Georgia, "Source Serif 4", serif; }}
    main {{ max-width: 820px; margin: 0 auto; padding: 48px 28px 72px; }}
    h1, h2 {{ font-weight: 600; letter-spacing: -0.02em; }}
    h1 {{ font-size: 2rem; margin-bottom: 0.2rem; }}
    .meta {{ color: #667084; font-family: "Segoe UI", sans-serif; font-size: 0.92rem; }}
    section {{ margin-top: 1.8rem; }}
    pre {{ background: #1c2430; color: #f4f0e8; padding: 16px; overflow: auto; border-radius: 10px; font-size: 0.86rem; }}
    table {{ width: 100%; border-collapse: collapse; font-family: "Segoe UI", sans-serif; font-size: 0.9rem; }}
    th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #e0d8cc; }}
    img {{ width: 100%; height: auto; background: white; border-radius: 12px; }}
    ul {{ padding-left: 1.2rem; }}
  </style>
</head>
<body>
  <main>
    <p class="meta">AI Data Analyst · {html.escape(created)}</p>
    <h1>Analyst briefing</h1>
    <section>
      <h2>Question</h2>
      <p>{html.escape(question)}</p>
    </section>
    <section>
      <h2>Answer</h2>
      <p>{html.escape(answer)}</p>
    </section>
    <section>
      <h2>Insights</h2>
      {_html_list(insights)}
    </section>
    <section>
      <h2>Recommendations</h2>
      {_html_list(recommendations)}
    </section>
    <section>
      <h2>Data summary</h2>
      <ul>{summary_html}</ul>
    </section>
    <section>
      <h2>Chart</h2>
      {image_html or "<p>No chart was a fit for this result.</p>"}
    </section>
    <section>
      <h2>SQL</h2>
      <pre>{html.escape(sql)}</pre>
    </section>
    <section>
      <h2>Result preview</h2>
      {preview_html}
    </section>
  </main>
</body>
</html>
"""
    html_path = directory / f"{stem}.html"
    html_path.write_text(document, encoding="utf-8")
    return {
        "id": payload["id"],
        "markdown": md_path.name,
        "html": html_path.name,
        "chart": image_name,
    }
def _preview_table(columns: list[str], rows: list[dict[str, Any]]) -> str:
    if not columns or not rows:
        return "<p>No rows.</p>"
    head = "".join(f"<th>{html.escape(str(column))}</th>" for column in columns)
    body = []
    for row in rows[:15]:
        cells = []
        for column in columns:
            value = row.get(column, "")
            cells.append(f"<td>{html.escape('' if value is None else str(value))}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return "<table><thead><tr>" + head + "</tr></thead><tbody>" + "".join(body) + "</tbody></table>"
