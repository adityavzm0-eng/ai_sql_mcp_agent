"""Independent Database MCP Server (stdio transport).

Exposes read-only schema inspection, table listing, structure explanation,
SQL validation, and safe SQL execution tools via the Model Context Protocol.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from configuration.settings import DatabaseConfig, SecurityConfig
from database.connection import DatabaseManager
from database.sample_db import ensure_sample_database
from database.schema_inspector import SchemaInspector
from mcp_servers._common import create_mcp_server, to_json_text
from utils.logger import get_logger
from utils.security import mask_secrets
from utils.sql_validator import validate_identifier, validate_sql

logger = get_logger("database_mcp_server")

mcp = create_mcp_server(
    name="database-mcp-server",
    instructions=(
        "Database MCP Server for inspecting SQLite/MySQL schemas, listing tables, "
        "explaining database structures, and executing validated read-only SQL queries."
    ),
)


def _get_db_manager() -> DatabaseManager:
    db_cfg = DatabaseConfig()
    sec_cfg = SecurityConfig()
    if db_cfg.db_type == "sqlite":
        ensure_sample_database(db_cfg.resolved_sqlite_path())
    return DatabaseManager(db_config=db_cfg, security_config=sec_cfg)


@mcp.tool()
def db_list_tables() -> str:
    """List all tables in the active database along with their row counts and dialect."""
    manager = _get_db_manager()
    try:
        engine = manager.get_engine()
        inspector = SchemaInspector(engine)
        tables = inspector.list_tables()
        return to_json_text(
            {
                "success": True,
                "target": manager.db_config.masked_summary(),
                "read_only": manager.security_config.read_only_mode,
                "table_count": len(tables),
                "tables": tables,
            }
        )
    except Exception as exc:
        logger.exception("db_list_tables failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})
    finally:
        manager.dispose()


@mcp.tool()
def db_get_schema(table_name: str = "", include_sample_rows: bool = True) -> str:
    """Retrieve detailed database schema (columns, types, PKs, FKs, indexes, sample rows).

    Args:
        table_name: Optional specific table name. Leave empty to retrieve the full database schema.
        include_sample_rows: Include up to 2-3 sample rows per table when True.
    """
    manager = _get_db_manager()
    try:
        engine = manager.get_engine()
        inspector = SchemaInspector(engine)
        sample_count = 3 if include_sample_rows else 0
        if table_name.strip():
            schema = inspector.get_table_schema(table_name.strip(), sample_rows=sample_count)
            return to_json_text({"success": True, "schema": schema})
        full = inspector.get_full_schema(sample_rows=2 if include_sample_rows else 0)
        return to_json_text({"success": True, "schema": full})
    except Exception as exc:
        logger.exception("db_get_schema failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})
    finally:
        manager.dispose()


@mcp.tool()
def db_execute_sql(sql: str, max_rows: int = 200) -> str:
    """Validate and safely execute a read-only SQL query against the connected database.

    Args:
        sql: A single SELECT, WITH, or EXPLAIN SQL statement.
        max_rows: Maximum number of rows to return (capped by server security policy).
    """
    manager = _get_db_manager()
    try:
        capped_rows = max(1, min(int(max_rows), manager.security_config.max_query_rows))
        result = manager.execute_query(sql, max_rows=capped_rows)
        return to_json_text(result.to_dict())
    except Exception as exc:
        logger.exception("db_execute_sql failed")
        return to_json_text({"success": False, "sql": sql, "error": mask_secrets(str(exc))})
    finally:
        manager.dispose()


@mcp.tool()
def db_get_table_records(table_name: str, limit: int = 25, offset: int = 0) -> str:
    """Retrieve paginated records from a specific database table safely.

    Args:
        table_name: Exact name of the table to inspect.
        limit: Number of rows to fetch (1-200).
        offset: Row offset for pagination (>= 0).
    """
    manager = _get_db_manager()
    try:
        safe_table = validate_identifier(table_name)
        safe_limit = max(1, min(int(limit), manager.security_config.max_query_rows))
        safe_offset = max(0, int(offset))
        query = f"SELECT * FROM {safe_table} LIMIT {safe_limit} OFFSET {safe_offset}"
        result = manager.execute_query(query, max_rows=safe_limit)
        return to_json_text(result.to_dict())
    except Exception as exc:
        logger.exception("db_get_table_records failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})
    finally:
        manager.dispose()


@mcp.tool()
def db_explain_structure() -> str:
    """Explain the database structure, table roles, columns, and foreign-key join paths."""
    manager = _get_db_manager()
    try:
        engine = manager.get_engine()
        inspector = SchemaInspector(engine)
        explanation = inspector.explain_structure()
        return to_json_text(
            {
                "success": True,
                "target": manager.db_config.masked_summary(),
                "structure_summary": explanation,
            }
        )
    except Exception as exc:
        logger.exception("db_explain_structure failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})
    finally:
        manager.dispose()


@mcp.tool()
def db_validate_sql(sql: str) -> str:
    """Validate a SQL query for syntax, single-statement compliance, and read-only safety without running it.

    Args:
        sql: SQL statement to validate.
    """
    sec_cfg = SecurityConfig()
    res = validate_sql(
        sql,
        read_only=sec_cfg.read_only_mode,
        max_rows=sec_cfg.max_query_rows,
        allow_explain=True,
    )
    return to_json_text(
        {
            "is_valid": res.is_valid,
            "statement_type": res.statement_type,
            "normalized_sql": res.normalized_sql,
            "limit_applied": res.limit_applied,
            "reason": res.reason,
        }
    )


if __name__ == "__main__":
    logger.info("Starting Database MCP Server (DB_TYPE=%s)", os.getenv("DB_TYPE", "sqlite"))
    mcp.run(transport="stdio")
