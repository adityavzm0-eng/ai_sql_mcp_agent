"""SQLAlchemy database connection manager with read-only enforcement and safe query execution."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from configuration.settings import DatabaseConfig, SecurityConfig
from utils.logger import get_logger
from utils.security import mask_secrets
from utils.sql_validator import validate_sql

logger = get_logger(__name__)


@dataclass
class QueryExecutionResult:
    """Structured result of executing a SQL query."""

    success: bool
    sql: str
    columns: List[str] = field(default_factory=list)
    rows: List[Dict[str, Any]] = field(default_factory=list)
    row_count: int = 0
    execution_time_ms: float = 0.0
    limit_applied: bool = False
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "sql": self.sql,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "execution_time_ms": round(self.execution_time_ms, 2),
            "limit_applied": self.limit_applied,
            "error": self.error,
        }


class DatabaseManager:
    """Manages SQLite and MySQL connections with read-only defaults and SQL validation."""

    def __init__(
        self,
        db_config: Optional[DatabaseConfig] = None,
        security_config: Optional[SecurityConfig] = None,
    ) -> None:
        self.db_config = db_config or DatabaseConfig()
        self.security_config = security_config or SecurityConfig()
        self._engine: Optional[Engine] = None

    def get_engine(self) -> Engine:
        """Create or return the SQLAlchemy Engine."""
        if self._engine is not None:
            return self._engine

        url = self.db_config.build_sqlalchemy_url()
        connect_args: Dict[str, Any] = {}
        if self.db_config.db_type == "sqlite":
            connect_args["timeout"] = self.security_config.query_timeout_seconds
            connect_args["check_same_thread"] = False
        elif self.db_config.db_type == "mysql":
            connect_args["connect_timeout"] = self.security_config.query_timeout_seconds
            connect_args["read_timeout"] = self.security_config.query_timeout_seconds

        engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args)

        if self.security_config.read_only_mode:
            db_type = self.db_config.db_type

            @event.listens_for(engine, "connect")
            def _enforce_read_only(dbapi_connection: Any, connection_record: Any) -> None:
                cursor = dbapi_connection.cursor()
                try:
                    if db_type == "sqlite":
                        cursor.execute("PRAGMA query_only = ON;")
                    elif db_type == "mysql":
                        cursor.execute("SET SESSION TRANSACTION READ ONLY;")
                except Exception as exc:
                    logger.warning("Could not set connection-level read-only mode: %s", exc)
                finally:
                    cursor.close()

        self._engine = engine
        return self._engine

    def dispose(self) -> None:
        """Dispose the active SQLAlchemy engine."""
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def test_connection(self) -> Dict[str, Any]:
        """Verify connectivity to the configured database."""
        try:
            engine = self.get_engine()
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return {
                "connected": True,
                "db_type": self.db_config.db_type,
                "target": self.db_config.masked_summary(),
                "read_only": self.security_config.read_only_mode,
                "error": "",
            }
        except Exception as exc:
            return {
                "connected": False,
                "db_type": self.db_config.db_type,
                "target": self.db_config.masked_summary(),
                "read_only": self.security_config.read_only_mode,
                "error": mask_secrets(str(exc)),
            }

    def execute_query(self, sql: str, max_rows: Optional[int] = None) -> QueryExecutionResult:
        """Validate and safely execute a SQL query."""
        effective_limit = max_rows if max_rows is not None else self.security_config.max_query_rows
        validation = validate_sql(
            sql,
            read_only=self.security_config.read_only_mode,
            max_rows=effective_limit,
            allow_explain=True,
        )
        if not validation.is_valid:
            return QueryExecutionResult(
                success=False,
                sql=sql,
                error=f"SQL Validation Failed: {validation.reason}",
            )

        start = time.perf_counter()
        try:
            engine = self.get_engine()
            with engine.connect() as conn:
                result = conn.execute(text(validation.normalized_sql))
                columns = list(result.keys())
                raw_rows = result.fetchmany(effective_limit)
                rows = [
                    {col: self._serialize_value(val) for col, val in zip(columns, row)}
                    for row in raw_rows
                ]
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return QueryExecutionResult(
                success=True,
                sql=validation.normalized_sql,
                columns=columns,
                rows=rows,
                row_count=len(rows),
                execution_time_ms=elapsed_ms,
                limit_applied=validation.limit_applied,
            )
        except SQLAlchemyError as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return QueryExecutionResult(
                success=False,
                sql=validation.normalized_sql,
                execution_time_ms=elapsed_ms,
                error=mask_secrets(str(exc.__cause__ or exc)),
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return QueryExecutionResult(
                success=False,
                sql=validation.normalized_sql,
                execution_time_ms=elapsed_ms,
                error=mask_secrets(str(exc)),
            )

    @staticmethod
    def _serialize_value(val: Any) -> Any:
        """Convert database values into JSON-serializable primitives."""
        if val is None or isinstance(val, (str, int, float, bool)):
            return val
        if isinstance(val, bytes):
            return val.decode("utf-8", errors="replace")
        return str(val)
