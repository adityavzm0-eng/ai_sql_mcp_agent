"""SQL query validation and injection prevention using sqlparse."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import sqlparse
from sqlparse import tokens as T

FORBIDDEN_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "REPLACE",
    "MERGE",
    "UPSERT",
    "GRANT",
    "REVOKE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "REINDEX",
    "LOAD",
    "COPY",
    "CALL",
    "EXEC",
    "EXECUTE",
    "SET",
    "USE",
    "LOCK",
    "UNLOCK",
    "HANDLER",
    "RENAME",
    "SHUTDOWN",
    "KILL",
    "COMMIT",
    "ROLLBACK",
    "SAVEPOINT",
}

FORBIDDEN_PATTERNS = [
    (re.compile(r"\bINTO\s+(OUTFILE|DUMPFILE)\b", re.IGNORECASE), "File export clauses (INTO OUTFILE/DUMPFILE) are blocked."),
    (re.compile(r"\bLOAD_FILE\s*\(", re.IGNORECASE), "LOAD_FILE() is blocked."),
    (re.compile(r"\bXP_CMDSHELL\b", re.IGNORECASE), "xp_cmdshell is blocked."),
    (re.compile(r"\b(SLEEP|BENCHMARK|PG_SLEEP|WAITFOR)\b", re.IGNORECASE), "Time-delay / side-channel functions are blocked."),
    (re.compile(r"\bSQLITE_MASTER\b|\bSQLITE_TEMP_MASTER\b", re.IGNORECASE), "Direct modification or raw sqlite_master tampering is restricted; use schema tools."),
]

IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass
class SQLValidationResult:
    """Result of validating a SQL statement."""

    is_valid: bool
    normalized_sql: str
    statement_type: str
    reason: str = ""
    limit_applied: bool = False


def validate_identifier(name: str) -> str:
    """Validate a SQL table or column identifier to prevent SQL injection."""
    if not name or not IDENTIFIER_RE.match(name.strip()):
        raise ValueError(f"Unsafe SQL identifier: {name!r}")
    return name.strip()


def _strip_comments_and_whitespace(sql: str) -> str:
    return sqlparse.format(sql, strip_comments=True).strip()


def _has_top_level_limit(statement: sqlparse.sql.Statement) -> bool:
    for token in statement.tokens:
        if token.ttype in T.Keyword and token.value.upper() == "LIMIT":
            return True
    return False


def validate_sql(
    sql: str,
    read_only: bool = True,
    max_rows: int = 500,
    allow_explain: bool = True,
) -> SQLValidationResult:
    """
    Validate a SQL query for safety, single-statement execution, and read-only compliance.

    Args:
        sql: Raw SQL string (may include markdown fences, which are stripped cleanly).
        read_only: Enforce read-only SELECT / WITH / EXPLAIN queries.
        max_rows: Default/maximum row limit applied when SELECT lacks LIMIT.
        allow_explain: Whether EXPLAIN / EXPLAIN QUERY PLAN is permitted.
    """
    if not sql or not isinstance(sql, str):
        return SQLValidationResult(False, "", "UNKNOWN", "SQL query cannot be empty.")

    cleaned = sql.strip()
    # Strip markdown ```sql ... ``` fences if present
    fence_match = re.match(r"^```(?:sql)?\s*(.*?)\s*```$", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    if not cleaned:
        return SQLValidationResult(False, "", "UNKNOWN", "SQL query cannot be empty.")

    parsed_statements = [stmt for stmt in sqlparse.parse(cleaned) if str(stmt).strip(" ;\t\r\n")]
    if not parsed_statements:
        return SQLValidationResult(False, "", "UNKNOWN", "No executable SQL statement found.")

    if len(parsed_statements) > 1:
        return SQLValidationResult(
            False,
            "",
            "MULTI_STATEMENT",
            "Multiple SQL statements are not allowed. Submit one query at a time.",
        )

    stmt = parsed_statements[0]
    stripped_no_comments = _strip_comments_and_whitespace(str(stmt)).rstrip(";").strip()
    if not stripped_no_comments:
        return SQLValidationResult(False, "", "UNKNOWN", "SQL query contains only comments.")

    # Check leading keyword outside comments
    first_token = None
    for tok in stmt.flatten():
        if tok.ttype in (T.Whitespace, T.Whitespace.Newline, T.Comment.Single, T.Comment.Multiline):
            continue
        first_token = tok
        break

    leading_kw = first_token.value.upper() if first_token else ""
    stmt_type = stmt.get_type() or leading_kw or "UNKNOWN"

    allowed_leading = {"SELECT", "WITH"}
    if allow_explain:
        allowed_leading.add("EXPLAIN")

    if read_only:
        if leading_kw not in allowed_leading:
            return SQLValidationResult(
                False,
                "",
                stmt_type,
                f"Read-only mode blocks '{leading_kw or stmt_type}' statements. Only SELECT/WITH queries are allowed.",
            )

        # Scan all non-literal, non-comment tokens for forbidden keywords
        for tok in stmt.flatten():
            if tok.ttype in (
                T.Literal.String.Single,
                T.Literal.String.Symbol,
                T.Comment.Single,
                T.Comment.Multiline,
                T.Whitespace,
                T.Whitespace.Newline,
            ):
                continue
            upper_val = tok.value.upper()
            if tok.ttype in T.Keyword or tok.is_keyword:
                if upper_val in FORBIDDEN_KEYWORDS:
                    return SQLValidationResult(
                        False,
                        "",
                        stmt_type,
                        f"Forbidden SQL keyword '{upper_val}' detected in read-only mode.",
                    )

    # Check dangerous function/clause patterns (strip string literals first to reduce false positives)
    without_literals = []
    for tok in stmt.flatten():
        if tok.ttype in (T.Literal.String.Single, T.Comment.Single, T.Comment.Multiline):
            without_literals.append("''")
        else:
            without_literals.append(tok.value)
    scan_text = "".join(without_literals)

    for pattern, reason in FORBIDDEN_PATTERNS:
        if pattern.search(scan_text):
            return SQLValidationResult(False, "", stmt_type, reason)

    # Enforce default LIMIT on SELECT/WITH queries when absent
    final_sql = stripped_no_comments
    limit_applied = False
    if max_rows > 0 and leading_kw in {"SELECT", "WITH"} and not _has_top_level_limit(stmt):
        final_sql = f"{final_sql} LIMIT {int(max_rows)}"
        limit_applied = True

    return SQLValidationResult(
        is_valid=True,
        normalized_sql=final_sql,
        statement_type=stmt_type,
        reason="Query passed security and read-only validation.",
        limit_applied=limit_applied,
    )
