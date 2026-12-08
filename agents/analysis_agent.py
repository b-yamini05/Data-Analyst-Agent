"""Analysis specialist: clean a result set, measure it, and explain it."""
from __future__ import annotations
import json
from typing import Any
import pandas as pd
from modules.data_analyzer import clean_frame, summarize
from utils.ai_helper import AIError
from utils.helpers import num, to_jsonable
NARRATIVE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "answer": {"type": "STRING"},
        "insights": {"type": "ARRAY", "items": {"type": "STRING"}},
        "recommendations": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["answer", "insights", "recommendations"],
}
_SYSTEM = """You are the analysis specialist for an executive audience.
Write from the statistics JSON only. Do not invent numbers, customers, or causes that are not supported by those statistics.
Return JSON with:
- answer: 2 to 4 sentences in plain language that directly answer the question
- insights: 3 short bullets on drivers, changes, concentration, or gaps visible in the stats
- recommendations: 3 practical next actions a manager could take
If row_count is 0, say that nothing matched and do not invent a trend.
Name the periods and segments exactly as they appear.
Percent changes are already in percent points (12.5 means 12.5%).
"""
class AnalysisAgent:
    """Cleans query results and turns measured findings into a briefing."""
    def run(self, frame: pd.DataFrame, question: str) -> tuple[pd.DataFrame, dict[str, Any]]:
        cleaned, notes = clean_frame(frame)
        stats = summarize(cleaned)
        stats["cleaning_notes"] = notes
        return cleaned, to_jsonable(stats)
    def narrate(self, question: str, stats: dict[str, Any], ai, sql: str) -> dict[str, Any]:
        """Ask Gemini for the briefing, and fall back to the measured stats if it fails."""
        payload = json.dumps(to_jsonable(stats), default=str)[:12000]
        user = (
            f"Question: {question}\n\n"
            f"SQL that produced the result:\n{sql}\n\n"
            f"Statistics:\n{payload}"
        )
        try:
            raw = ai.generate_json(
                system=_SYSTEM,
                user=user,
                schema=NARRATIVE_SCHEMA,
                temperature=0.2,
            )
        except AIError:
            narrative = statistical_narrative(question, stats)
            narrative["source"] = "statistical"
            return narrative
        insights = [str(item).strip() for item in raw.get("insights") or [] if str(item).strip()]
        recommendations = [
            str(item).strip() for item in raw.get("recommendations") or [] if str(item).strip()
        ]
        answer = str(raw.get("answer") or "").strip()
        if not answer:
            narrative = statistical_narrative(question, stats)
            narrative["source"] = "statistical"
            return narrative
        return {
            "answer": answer,
            "insights": insights[:5],
            "recommendations": recommendations[:5],
            "source": "gemini",
        }
def statistical_narrative(question: str, stats: dict[str, Any]) -> dict[str, Any]:
    """A briefing built only from computed statistics, used when Gemini is unavailable."""
    if not stats or stats.get("row_count", 0) == 0:
        return {
            "answer": "The query ran, and it returned no rows for that question.",
            "insights": ["No matching records were found in the connected database."],
            "recommendations": [
                "Widen the date range or confirm the sample database is loaded.",
                "Check whether the question should include pending or refunded orders.",
                "Ask for a broader cut, such as revenue by category for all of 2025 and 2026.",
            ],
        }
    sentences = [f"The result has {stats['row_count']} rows."]
    insights: list[str] = []
    numeric = stats.get("numeric") or {}
    for name, summary in list(numeric.items())[:2]:
        if summary.get("sum") is not None:
            sentences.append(f"The total of {name} is {summary['sum']}.")
        elif summary.get("mean") is not None:
            sentences.append(f"The average {name} is {summary['mean']}.")
    growth = stats.get("growth") or {}
    metrics = growth.get("metrics") or {}
    if growth and metrics:
        metric_name, change = next(iter(metrics.items()))
        pct = change.get("pct_change")
        if pct is None:
            insights.append(
                f"{metric_name} moved from {change.get('previous')} in {growth.get('previous_period')} "
                f"to {change.get('latest')} in {growth.get('latest_period')}."
            )
        else:
            direction = "up" if pct > 0 else "down" if pct < 0 else "flat"
            insights.append(
                f"{metric_name} is {direction} {abs(pct)}% in {growth.get('latest_period')} "
                f"versus {growth.get('previous_period')}."
            )
    yoy = (growth or {}).get("year_over_year") or {}
    yoy_metrics = yoy.get("metrics") or {}
    if yoy_metrics:
        metric_name, change = next(iter(yoy_metrics.items()))
        insights.append(
            f"Year over year, {metric_name} went from {change.get('previous')} in {yoy.get('baseline_period')} "
            f"to {change.get('latest')} in {yoy.get('latest_period')} "
            f"({change.get('pct_change')}%)."
        )
    leaders = stats.get("leaders") or {}
    top = (leaders.get("top") or [])[:3]
    if top:
        rendered = ", ".join(f"{item['name']} ({item['value']})" for item in top)
        insights.append(
            f"Largest {leaders.get('dimension')} values by {leaders.get('metric')}: {rendered}."
        )
        leader_value = top[0].get("value") or 0
        total = (numeric.get(leaders.get("metric") or "") or {}).get("sum")
        if total and leader_value:
            share = num(float(leader_value) / float(total) * 100, 1)
            if share is not None:
                insights.append(f"{top[0]['name']} accounts for about {share}% of summed {leaders.get('metric')}.")
    if not insights:
        insights.append("The result is a small summary table, so the totals above are the finding.")
    recommendations = [
        "Compare the leading segment with the weakest one before changing spend or inventory.",
        "Repeat the question for the prior year if this cut covers only one period.",
        "Open the SQL and row preview to confirm the filter matches the decision you need to make.",
    ]
    if growth and metrics:
        recommendations[0] = (
            f"Review what changed between {growth.get('previous_period')} and {growth.get('latest_period')} "
            "before treating the latest month as a new baseline."
        )
    return {
        "answer": " ".join(sentences),
        "insights": insights[:5],
        "recommendations": recommendations,
    }