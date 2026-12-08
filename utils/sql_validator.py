"""Read-only SQL gate.
The validator is the safety boundary in front of SQLite and MySQL. Gemini is
instructed to emit SELECT statements, and this module rejects anything else
before a cursor ever sees it.
"""
from __future__ import annotations
import re
class SQLValidationError(ValueError):
    """The statement is empty, stacked, or not a read-only query."""
_MAX_SQL_LENGTH = 8000
# Whole-word denylist. REPLACE() is intentionally absent because it is a
# string function; REPLACE INTO is checked separately.
_FORBIDDEN = re.compile(
    r"\b("
    r"insert|update|delete|drop|alter|truncate|create|grant|revoke|attach|"
    r"detach|vacuum|reindex|pragma|begin|commit|rollback|copy|load|call|"
    r"execute|exec|merge|rename|lock|unlock|handler|do|set|use|into|"
    r"outfile|dumpfile|load_extension|for\s+update"
    r")\b",
    re.IGNORECASE,
)
_REPLACE_INTO = re.compile(r"\breplace\s+into\b", re.IGNORECASE)
_READ_START = re.compile(r"(select|with)\b", re.IGNORECASE)
def _strip_comments(sql: str) -> str:
    """Remove comments without treating comment markers inside strings as real."""
    output: list[str] = []
    index = 0
    length = len(sql)
    while index < length:
        char = sql[index]
        if char == "'":
            output.append(char)
            index += 1
            while index < length:
                output.append(sql[index])
                if sql[index] == "'":
                    if index + 1 < length and sql[index + 1] == "'":
                        output.append(sql[index + 1])
                        index += 2
                        continue
                    index += 1
                    break
                index += 1
            continue
        if sql.startswith("--", index):
            newline = sql.find("\n", index)
            index = length if newline == -1 else newline
            continue
        if sql.startswith("/*", index):
            end = sql.find("*/", index + 2)
            if end == -1:
                raise SQLValidationError("Unclosed block comment.")
            index = end + 2
            output.append(" ")
            continue
        output.append(char)
        index += 1
    return "".join(output)
def _mask_strings(sql: str) -> str:
    """Replace single-quoted literals so keywords inside values are ignored."""
    output: list[str] = []
    index = 0
    length = len(sql)
    while index < length:
        if sql[index] != "'":
            output.append(sql[index])
            index += 1
            continue
        output.append("''")
        index += 1
        while index < length:
            if sql[index] == "'":
                if index + 1 < length and sql[index + 1] == "'":
                    index += 2
                    continue
                index += 1
                break
            index += 1
    return "".join(output)
def validate_select_sql(sql: str) -> str:
    """Return a cleaned statement, or raise SQLValidationError.
    A single trailing semicolon is accepted. Stacked statements, writes,
    and dialect features that can export or mutate data are not.
    """
    if sql is None or not str(sql).strip():
        raise SQLValidationError("The model did not return a SQL statement.")
    if "\x00" in sql:
        raise SQLValidationError("The statement contains a null byte.")
    if len(sql) > _MAX_SQL_LENGTH:
        raise SQLValidationError("The statement is too long.")
    without_comments = _strip_comments(sql).strip()
    masked = _mask_strings(without_comments).strip()
    if masked.endswith(";"):
        masked = masked[:-1].rstrip()
    if ";" in masked:
        raise SQLValidationError("Only a single read-only statement is allowed.")
    if _REPLACE_INTO.search(masked):
        raise SQLValidationError("REPLACE INTO is not allowed.")
    match = _FORBIDDEN.search(masked)
    if match:
        keyword = re.sub(r"\s+", " ", match.group(0)).upper()
        raise SQLValidationError(f"{keyword} statements are blocked. Only SELECT queries are allowed.")
    body = masked.lstrip("(").lstrip()
    if not _READ_START.match(body):
        raise SQLValidationError("Only SELECT queries (including WITH … SELECT) are allowed.")
    return without_comments.rstrip().rstrip(";").strip()