"""Database package for SQLite/MySQL connections, schema inspection, and sample data."""

from database.connection import DatabaseManager, QueryExecutionResult
from database.sample_db import ensure_sample_data_files, ensure_sample_database
from database.schema_inspector import SchemaInspector

__all__ = [
    "DatabaseManager",
    "QueryExecutionResult",
    "SchemaInspector",
    "ensure_sample_data_files",
    "ensure_sample_database",
]
