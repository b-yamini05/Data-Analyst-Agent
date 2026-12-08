"""SQL specialist: natural language to a single read-only query, with repair."""
from __future__ import annotations
import re
from dataclasses import dataclass
from modules.query_executor import QueryExecutionError, QueryExecutor, QueryResult
from utils.ai_helper import AIError
from utils.helpers import truncate
from utils.sql_validator import SQLValidationError
SQL_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "sql": {"type": "STRING"},
        "explanation": {"type": "STRING"},
        "refused": {"type": "BOOLEAN"},
        "refusal_reason": {"type": "STRING"},
    },
    "required": ["sql", "explanation", "refused", "refusal_reason"],
}
_FENCE = re.compile(r"^```(?:sql)?\s*|\s*```$", re.IGNORECASE)
_SYSTEM = """You are the SQL specialist for a business analyst.
Translate the user's question into one read-only SQL query for the dialect and schema provided.
Rules:
- Output JSON only, matching the schema.
- The sql field must be a single SELECT or WITH … SELECT statement.
- Never emit INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, REPLACE INTO, ATTACH, PRAGMA, or multiple statements.
- Use only tables, views, and columns that appear in the schema.
- Prefer aggregated results (GROUP BY) over dumping raw rows.
- When the schema includes completed_sales, use it for revenue, profit, and sales questions. It already excludes pending and refunded orders.
- Filter dates only when the user names a period. The sample data ends in November 2026, not "today".
- If the user asks to change, delete, or export data, set refused to true, leave sql empty, and explain why in refusal_reason.
- Keep explanation to one sentence.
- Do not wrap the SQL in markdown.
"""
_FEW_SHOT = """
Example question: What was total revenue by product category in 2026?
Example sql:
SELECT category, ROUND(SUM(revenue), 2) AS revenue
FROM completed_sales
WHERE order_date >= '2026-01-01' AND order_date < '2027-01-01'
GROUP BY category
ORDER BY revenue DESC
"""
class SQLAgentError(RuntimeError):
    """The specialist could not produce a query the database would run."""
    def __init__(self, message: str, sql: str | None = None) -> None:
        super().__init__(message)
        self.sql = sql
@dataclass
class SQLAnswer:
    refused: bool
    refusal_reason: str
    sql: str
    explanation: str
    result: QueryResult | None
    attempts: int
def _clean_sql(sql: str) -> str:
    return _FENCE.sub("", (sql or "").strip()).strip()
class SQLAgent:
    """Turns a business question into a safe query and executes it."""
    def __init__(self, ai, executor: QueryExecutor | None = None, max_retries: int = 2) -> None:
        self.ai = ai
        self.executor = executor or QueryExecutor()
        self.max_retries = max_retries
    def run(
        self,
        question: str,
        schema_prompt: str,
        history: list[dict[str, str]] | None = None,
    ) -> SQLAnswer:
        prior_sql = ""
        error = ""
        last_sql = ""
        total_attempts = self.max_retries + 1
        for attempt in range(1, total_attempts + 1):
            generated = self._generate(question, schema_prompt, history or [], prior_sql, error)
            if generated.get("refused"):
                return SQLAnswer(
                    refused=True,
                    refusal_reason=str(generated.get("refusal_reason") or "That request is not a read-only analysis."),
                    sql="",
                    explanation="",
                    result=None,
                    attempts=attempt,
                )
            last_sql = _clean_sql(str(generated.get("sql") or ""))
            explanation = str(generated.get("explanation") or "").strip()
            try:
                result = self.executor.execute(last_sql)
            except (SQLValidationError, QueryExecutionError) as exc:
                prior_sql = last_sql
                error = str(exc)
                if attempt == total_attempts:
                    raise SQLAgentError(
                        f"The query still failed after {self.max_retries} repair attempts: {error}",
                        sql=last_sql,
                    ) from exc
                continue
            return SQLAnswer(
                refused=False,
                refusal_reason="",
                sql=result.sql,
                explanation=explanation,
                result=result,
                attempts=attempt,
            )
        raise SQLAgentError("No query was produced.", sql=last_sql)
    def _generate(
        self,
        question: str,
        schema_prompt: str,
        history: list[dict[str, str]],
        prior_sql: str,
        error: str,
    ) -> dict:
        history_lines = []
        for turn in history[-6:]:
            role = turn.get("role", "user")
            content = truncate(turn.get("content", ""), 400)
            if content:
                history_lines.append(f"{role}: {content}")
        repair = ""
        if error:
            repair = (
                "\nThe previous query failed. Fix it while keeping the same analytical intent.\n"
                f"Previous SQL:\n{prior_sql}\n"
                f"Error:\n{error}\n"
            )
        example = _FEW_SHOT if "completed_sales" in schema_prompt else ""
        user = (
            f"{schema_prompt}\n\n"
            f"{example}\n"
            "Conversation, only to resolve references such as 'that' or 'the same period':\n"
            f"{chr(10).join(history_lines) or '(none)'}\n\n"
            f"Question: {question}\n"
            f"{repair}"
        )
        try:
            return self.ai.generate_json(system=_SYSTEM, user=user, schema=SQL_SCHEMA, temperature=0.0)
        except AIError:
            raise