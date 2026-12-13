"""Persistent query history manager backed by local JSON/SQLite storage."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class QueryHistoryEntry:
    """Represents a single historical interaction or SQL query execution."""

    id: Optional[int] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
    question: str = ""
    sql_query: str = ""
    explanation: str = ""
    row_count: int = 0
    execution_time_ms: float = 0.0
    status: str = "success"  # success | error | info
    tools_used: List[str] = field(default_factory=list)
    db_target: str = ""
    error_message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class QueryHistoryManager:
    """Stores and retrieves query history in a dedicated local SQLite history database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS query_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    question TEXT NOT NULL,
                    sql_query TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    row_count INTEGER NOT NULL DEFAULT 0,
                    execution_time_ms REAL NOT NULL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'success',
                    tools_used_json TEXT NOT NULL DEFAULT '[]',
                    db_target TEXT NOT NULL DEFAULT '',
                    error_message TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.commit()

    def add_entry(self, entry: QueryHistoryEntry) -> int:
        """Persist a new QueryHistoryEntry and return its row ID."""
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO query_history (
                    timestamp, question, sql_query, explanation, row_count,
                    execution_time_ms, status, tools_used_json, db_target, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.timestamp,
                    entry.question,
                    entry.sql_query,
                    entry.explanation,
                    int(entry.row_count),
                    float(entry.execution_time_ms),
                    entry.status,
                    json.dumps(entry.tools_used),
                    entry.db_target,
                    entry.error_message,
                ),
            )
            conn.commit()
            return int(cur.lastrowid or 0)

    def list_entries(self, limit: int = 50) -> List[QueryHistoryEntry]:
        """Return recent query history entries, newest first."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM query_history ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()

        entries: List[QueryHistoryEntry] = []
        for row in rows:
            try:
                tools = json.loads(row["tools_used_json"] or "[]")
            except json.JSONDecodeError:
                tools = []
            entries.append(
                QueryHistoryEntry(
                    id=row["id"],
                    timestamp=row["timestamp"],
                    question=row["question"],
                    sql_query=row["sql_query"],
                    explanation=row["explanation"],
                    row_count=row["row_count"],
                    execution_time_ms=row["execution_time_ms"],
                    status=row["status"],
                    tools_used=tools,
                    db_target=row["db_target"],
                    error_message=row["error_message"],
                )
            )
        return entries

    def clear(self) -> None:
        """Delete all stored query history entries."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM query_history")
            conn.commit()
