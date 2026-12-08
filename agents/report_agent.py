"""Report specialist: assemble a finished briefing from one analysis."""
from __future__ import annotations
from typing import Any
from modules.report_generator import generate_report
class ReportAgent:
    """Prepares the downloadable Markdown and HTML briefing."""
    def run(self, payload: dict[str, Any]) -> dict[str, str]:
        if not payload.get("id"):
            raise ValueError("A stored analysis is required before a report can be written.")
        if payload.get("refused"):
            raise ValueError("Refused questions do not produce a report.")
        return generate_report(payload)