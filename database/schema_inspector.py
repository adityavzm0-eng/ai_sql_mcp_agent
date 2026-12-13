"""Automatic database schema detection and structural explanation."""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from utils.sql_validator import validate_identifier


class SchemaInspector:
    """Inspects SQLite and MySQL database schemas via SQLAlchemy Inspector."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def list_tables(self) -> List[Dict[str, Any]]:
        """Return all user tables with row counts."""
        inspector = inspect(self.engine)
        table_names = sorted(inspector.get_table_names())
        results: List[Dict[str, Any]] = []

        with self.engine.connect() as conn:
            for table in table_names:
                safe_table = validate_identifier(table)
                count_val = conn.execute(text(f"SELECT COUNT(*) FROM {safe_table}")).scalar()
                results.append({"table_name": table, "row_count": int(count_val or 0)})
        return results

    def get_table_schema(self, table_name: str, sample_rows: int = 3) -> Dict[str, Any]:
        """Return detailed column, primary key, foreign key, index, and sample data info."""
        inspector = inspect(self.engine)
        available = inspector.get_table_names()
        if table_name not in available:
            raise ValueError(f"Table '{table_name}' not found. Available tables: {sorted(available)}")

        safe_table = validate_identifier(table_name)
        pk_info = inspector.get_pk_constraint(table_name) or {}
        pk_cols = set(pk_info.get("constrained_columns") or [])

        columns = []
        for col in inspector.get_columns(table_name):
            columns.append(
                {
                    "name": col["name"],
                    "type": str(col["type"]),
                    "nullable": bool(col.get("nullable", True)),
                    "primary_key": col["name"] in pk_cols,
                    "default": str(col["default"]) if col.get("default") is not None else None,
                }
            )

        foreign_keys = []
        for fk in inspector.get_foreign_keys(table_name):
            foreign_keys.append(
                {
                    "columns": fk.get("constrained_columns", []),
                    "referred_table": fk.get("referred_table"),
                    "referred_columns": fk.get("referred_columns", []),
                }
            )

        indexes = []
        for idx in inspector.get_indexes(table_name):
            indexes.append(
                {
                    "name": idx.get("name"),
                    "columns": idx.get("column_names", []),
                    "unique": bool(idx.get("unique", False)),
                }
            )

        samples: List[Dict[str, Any]] = []
        row_count = 0
        with self.engine.connect() as conn:
            row_count = int(conn.execute(text(f"SELECT COUNT(*) FROM {safe_table}")).scalar() or 0)
            if sample_rows > 0:
                res = conn.execute(text(f"SELECT * FROM {safe_table} LIMIT {int(sample_rows)}"))
                keys = list(res.keys())
                for row in res.fetchall():
                    samples.append({k: (str(v) if v is not None and not isinstance(v, (str, int, float, bool)) else v) for k, v in zip(keys, row)})

        return {
            "table_name": table_name,
            "row_count": row_count,
            "columns": columns,
            "primary_keys": sorted(pk_cols),
            "foreign_keys": foreign_keys,
            "indexes": indexes,
            "sample_rows": samples,
        }

    def get_full_schema(self, sample_rows: int = 2) -> Dict[str, Any]:
        """Return schemas for all tables and a summary of relationships."""
        inspector = inspect(self.engine)
        table_names = sorted(inspector.get_table_names())
        tables: Dict[str, Any] = {}
        relationships: List[Dict[str, Any]] = []

        for tbl in table_names:
            schema = self.get_table_schema(tbl, sample_rows=sample_rows)
            tables[tbl] = schema
            for fk in schema["foreign_keys"]:
                relationships.append(
                    {
                        "from_table": tbl,
                        "from_columns": fk["columns"],
                        "to_table": fk["referred_table"],
                        "to_columns": fk["referred_columns"],
                    }
                )

        return {
            "dialect": self.engine.dialect.name,
            "table_count": len(table_names),
            "tables": tables,
            "relationships": relationships,
        }

    def explain_structure(self) -> str:
        """Generate a concise human- and LLM-friendly explanation of the database structure."""
        full = self.get_full_schema(sample_rows=0)
        lines: List[str] = [
            f"Database Dialect: {full['dialect']}",
            f"Total Tables: {full['table_count']}",
            "",
            "Tables & Columns:",
        ]
        for tbl_name, tbl_info in full["tables"].items():
            col_parts = []
            for c in tbl_info["columns"]:
                flags = []
                if c["primary_key"]:
                    flags.append("PK")
                if not c["nullable"]:
                    flags.append("NOT NULL")
                flag_str = f" [{', '.join(flags)}]" if flags else ""
                col_parts.append(f"{c['name']} ({c['type']}{flag_str})")
            lines.append(f"- {tbl_name} ({tbl_info['row_count']} rows): {', '.join(col_parts)}")

        if full["relationships"]:
            lines.append("")
            lines.append("Relationships (Foreign Keys / Join Paths):")
            for rel in full["relationships"]:
                lines.append(
                    f"- {rel['from_table']}.{','.join(rel['from_columns'])} -> "
                    f"{rel['to_table']}.{','.join(rel['to_columns'])}"
                )
        else:
            lines.append("")
            lines.append("Relationships: No explicit foreign keys defined.")

        return "\n".join(lines)
