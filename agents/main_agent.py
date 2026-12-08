
"""Manager agent. Routes one question through SQL, analysis, and storage."""
from __future__ import annotations
import json
import threading
import uuid
from datetime import datetime
from typing import Any
from agents.analysis_agent import AnalysisAgent
from agents.report_agent import ReportAgent
from agents.sql_agent import SQLAgent, SQLAgentError
from config import Config
from database.db_connection import DatabaseError, inspect_schema
from modules.chart_generator import build_chart_spec, plotly_figure
from modules.query_executor import QueryExecutor
from utils.helpers import frame_records, to_jsonable
_lock = threading.Lock()
class MainAgent:
    """Coordinates the specialist agents and keeps each run on disk.
    The manager does not write SQL or statistics. It inspects the schema,
    asks the SQL agent for a result, asks the analysis agent to measure and
    explain it, and hands the stored run to the report agent on request.
    """
    def __init__(self, ai=None, executor: QueryExecutor | None = None) -> None:
        from utils.ai_helper import GeminiClient
        self.ai = ai or GeminiClient()
        self.executor = executor or QueryExecutor()
        self.sql_agent = SQLAgent(self.ai, executor=self.executor)
        self.analysis_agent = AnalysisAgent()
        self.report_agent = ReportAgent()
    def answer(self, question: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValueError("Enter a business question.")
        if len(question) > 2000:
            raise ValueError("Ask the question in 2000 characters or fewer.")
        try:
            schema = inspect_schema()
        except DatabaseError:
            raise
        if not schema["relations"]:
            raise DatabaseError("The connected database has no tables to query.")
        outcome = self.sql_agent.run(question, schema["prompt"], history)
        if outcome.refused:
            payload = {
                "id": _new_id(),
                "created_at": _now(),
                "question": question,
                "refused": True,
                "answer": outcome.refusal_reason,
                "insights": [],
                "recommendations": [],
                "sql": "",
                "explanation": "",
                "attempts": outcome.attempts,
                "columns": [],
                "preview": [],
                "rows": [],
                "row_count": 0,
                "truncated": False,
                "stats": {},
                "chart": None,
                "chart_spec": None,
                "chart_type": None,
                "warnings": [],
                "narrative_source": "policy",
            }
            _save(payload)
            return payload
        frame = outcome.result.frame
        cleaned, stats = self.analysis_agent.run(frame, question)
        narrative = self.analysis_agent.narrate(question, stats, self.ai, outcome.sql)
        spec = build_chart_spec(cleaned, question)
        chart = plotly_figure(spec)
        warnings = list(stats.get("cleaning_notes") or [])
        if outcome.result.truncated:
            warnings.append(
                f"The result was capped at {self.executor.max_rows} rows before analysis."
            )
        columns = [str(column) for column in cleaned.columns]
        payload = {
            "id": _new_id(),
            "created_at": _now(),
            "question": question,
            "refused": False,
            "answer": narrative["answer"],
            "insights": narrative["insights"],
            "recommendations": narrative["recommendations"],
            "sql": outcome.sql,
            "explanation": outcome.explanation,
            "attempts": outcome.attempts,
            "columns": columns,
            "preview": frame_records(cleaned, limit=15),
            "rows": frame_records(cleaned, limit=300),
            "row_count": outcome.result.row_count,
            "truncated": outcome.result.truncated,
            "stats": stats,
            "chart": chart,
            "chart_spec": spec,
            "chart_type": None if spec is None else spec.get("chart_type"),
            "warnings": warnings,
            "narrative_source": narrative["source"],
        }
        stored = to_jsonable(payload)
        _save(stored)
        return stored
    def get(self, analysis_id: str) -> dict[str, Any] | None:
        return load_run(analysis_id)
    def report(self, analysis_id: str) -> dict[str, str]:
        payload = load_run(analysis_id)
        if payload is None:
            raise KeyError(analysis_id)
        return self.report_agent.run(payload)
def _new_id() -> str:
    return uuid.uuid4().hex[:12]
def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
def _save(payload: dict[str, Any]) -> None:
    Config.RUN_DIR.mkdir(parents=True, exist_ok=True)
    path = Config.RUN_DIR / f"{payload['id']}.json"
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temporary.replace(path)
def load_run(analysis_id: str) -> dict[str, Any] | None:
    if not analysis_id or not analysis_id.isalnum():
        return None
    path = Config.RUN_DIR / f"{analysis_id}.json"
    if not path.is_file():
        return None
    with _lock:
        return json.loads(path.read_text(encoding="utf-8"))
def list_reports() -> list[dict[str, str]]:
    directory = Config.REPORT_DIR
    if not directory.exists():
        return []
    found = []
    for path in sorted(directory.glob("*.html"), reverse=True):
        stem = path.stem
        found.append(
            {
                "html": path.name,
                "markdown": f"{stem}.md" if (directory / f"{stem}.md").exists() else "",
                "chart": f"{stem}.png" if (directory / f"{stem}.png").exists() else "",
                "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
                "title": stem,
            }
        )
    return found