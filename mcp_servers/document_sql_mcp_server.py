"""Multi-Document & SQLite MCP Server (stdio transport).

Manages one or more uploaded CSV/Excel files simultaneously, mapping each
uploaded document into its own SQLite table inside active_document.db,
supporting cross-file SQL JOINs, keyword search across all uploaded files,
and strict read-only SQL validation.
"""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_servers._common import create_mcp_server, to_json_text
from utils.logger import get_logger
from utils.security import mask_secrets, validate_safe_path
from utils.sql_validator import validate_identifier, validate_sql

logger = get_logger("document_sql_mcp_server")

mcp = create_mcp_server(
    name="document-sql-mcp-server",
    instructions=(
        "Document SQL MCP Server. Loads one or more uploaded CSV/Excel files into "
        "SQLite tables, searches across all active uploaded documents, and executes "
        "validated read-only SQL queries strictly against the currently uploaded files."
    ),
)


def _uploads_dir() -> Path:
    raw = os.getenv("UPLOADS_DIR", str(PROJECT_ROOT / "uploads"))
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _active_db_path() -> Path:
    raw = os.getenv("ACTIVE_DOC_DB_PATH", str(PROJECT_ROOT / "database" / "active_document.db"))
    path = Path(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _meta_path() -> Path:
    return _active_db_path().with_suffix(".meta.json")


def _sanitize_identifier(raw_name: str, fallback_prefix: str = "item") -> str:
    base = re.sub(r"[^A-Za-z0-9_]", "_", str(raw_name).strip()).strip("_").lower()
    if not base:
        base = fallback_prefix
    if base[0].isdigit():
        base = f"{fallback_prefix}_{base}"
    return base


def _sanitize_column_names(columns: List[Any]) -> List[str]:
    seen: Dict[str, int] = {}
    cleaned: List[str] = []
    for idx, col in enumerate(columns):
        base = _sanitize_identifier(str(col), fallback_prefix=f"col_{idx + 1}")
        count = seen.get(base, 0)
        seen[base] = count + 1
        cleaned.append(base if count == 0 else f"{base}_{count + 1}")
    return cleaned


def _unique_table_name(stem: str, used: set[str]) -> str:
    base = _sanitize_identifier(stem, fallback_prefix="table")
    candidate = base
    suffix = 2
    while candidate in used:
        candidate = f"{base}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _serialize_val(val: Any) -> Any:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return None
    if isinstance(val, (str, int, float, bool)):
        return val
    return str(val)


def _drop_all_tables(conn: sqlite3.Connection) -> None:
    existing_tables = [
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    ]
    for tbl in existing_tables:
        safe_tbl = re.sub(r"[^A-Za-z0-9_]", "", tbl)
        if safe_tbl:
            conn.execute(f"DROP TABLE IF EXISTS {safe_tbl}")


def _ingest_files(file_specs: List[Dict[str, str]]) -> Dict[str, Any]:
    """Load a list of {file_path, sheet_name?} specs into active_document.db, replacing prior docs."""
    import pandas as pd

    uploads_root = _uploads_dir()
    db_path = _active_db_path()
    used_tables: set[str] = set()
    tables_meta: Dict[str, Any] = {}

    conn = sqlite3.connect(db_path)
    try:
        _drop_all_tables(conn)

        for spec in file_specs:
            file_path = str(spec.get("file_path", "")).strip()
            sheet_name = str(spec.get("sheet_name", "")).strip()
            if not file_path:
                continue

            resolved = validate_safe_path(file_path, [uploads_root])
            if not resolved.exists() or not resolved.is_file():
                raise FileNotFoundError(f"Uploaded file not found: {file_path}")

            suffix = resolved.suffix.lower()
            sheets: List[str] = []
            active_sheet = ""

            if suffix == ".csv":
                df = pd.read_csv(resolved)
            elif suffix in {".xlsx", ".xls"}:
                with pd.ExcelFile(resolved) as excel:
                    sheets = list(excel.sheet_names)
                active_sheet = sheet_name or sheets[0]
                if active_sheet not in sheets:
                    raise ValueError(f"Sheet '{active_sheet}' not found in {resolved.name}. Available: {sheets}")
                df = pd.read_excel(resolved, sheet_name=active_sheet)
            else:
                raise ValueError(f"Unsupported file format '{suffix}' for {resolved.name}. Use CSV or Excel.")

            if df.empty and len(df.columns) == 0:
                raise ValueError(f"Uploaded file '{resolved.name}' has no columns or data.")

            table_name = _unique_table_name(resolved.stem, used_tables)
            original_columns = [str(c) for c in df.columns]
            sql_columns = _sanitize_column_names(original_columns)
            df_clean = df.copy()
            df_clean.columns = sql_columns

            df_clean.to_sql(table_name, conn, if_exists="replace", index=False)
            pragma_rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
            sql_types = {row[1]: row[2] or "TEXT" for row in pragma_rows}

            column_details = []
            for orig_name, sql_name in zip(original_columns, sql_columns):
                series = df_clean[sql_name]
                samples = [_serialize_val(v) for v in series.dropna().head(3).tolist()]
                column_details.append(
                    {
                        "column_name": sql_name,
                        "original_name": orig_name,
                        "pandas_dtype": str(series.dtype),
                        "sqlite_type": sql_types.get(sql_name, "TEXT"),
                        "non_null_count": int(series.notnull().sum()),
                        "null_count": int(series.isnull().sum()),
                        "sample_values": samples,
                    }
                )

            sample_rows = [
                {col: _serialize_val(row[col]) for col in sql_columns}
                for row in df_clean.head(5).to_dict(orient="records")
            ]

            tables_meta[table_name] = {
                "file_name": resolved.name,
                "table_name": table_name,
                "available_sheets": sheets,
                "active_sheet": active_sheet,
                "row_count": int(len(df_clean)),
                "column_count": int(len(sql_columns)),
                "columns": column_details,
                "sample_rows": sample_rows,
            }

        conn.commit()
    finally:
        conn.close()

    if not tables_meta:
        raise ValueError("No valid files were provided.")

    first_table = next(iter(tables_meta.values()))
    metadata = {
        "loaded": True,
        "file_count": len(tables_meta),
        "table_names": list(tables_meta.keys()),
        "tables": tables_meta,
        # Backward-compatible top-level summary fields for single-file callers
        "file_name": ", ".join(t["file_name"] for t in tables_meta.values()),
        "table_name": first_table["table_name"],
        "available_sheets": first_table["available_sheets"],
        "active_sheet": first_table["active_sheet"],
        "row_count": sum(t["row_count"] for t in tables_meta.values()),
        "column_count": sum(t["column_count"] for t in tables_meta.values()),
        "columns": first_table["columns"],
        "sample_rows": first_table["sample_rows"],
    }
    _meta_path().write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    return metadata


@mcp.tool()
def load_uploaded_documents(files_json: str) -> str:
    """Load one or more uploaded CSV/Excel files into separate SQLite tables, replacing prior documents.

    Args:
        files_json: JSON list of objects, each with {"file_path": "...", "sheet_name": "optional"}.
    """
    try:
        parsed = json.loads(files_json)
        if not isinstance(parsed, list) or not parsed:
            return to_json_text({"success": False, "error": "files_json must be a non-empty JSON list."})
        metadata = _ingest_files(parsed)
        return to_json_text({"success": True, **metadata})
    except Exception as exc:
        logger.exception("load_uploaded_documents failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})


@mcp.tool()
def load_uploaded_document(file_path: str, sheet_name: str = "") -> str:
    """Load a single uploaded CSV or Excel file into the active SQLite database, replacing prior documents.

    Args:
        file_path: Path or filename inside the uploads directory.
        sheet_name: Optional Excel sheet name (defaults to the first sheet).
    """
    try:
        metadata = _ingest_files([{"file_path": file_path, "sheet_name": sheet_name}])
        return to_json_text({"success": True, **metadata})
    except Exception as exc:
        logger.exception("load_uploaded_document failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})


@mcp.tool()
def get_active_schema() -> str:
    """Return the schemas, tables, columns, data types, and sample rows of all currently uploaded documents."""
    meta_file = _meta_path()
    db_file = _active_db_path()
    if not meta_file.exists() or not db_file.exists():
        return to_json_text(
            {
                "success": False,
                "loaded": False,
                "error": "No documents are currently loaded. Please upload one or more CSV or Excel files first.",
            }
        )
    try:
        metadata = json.loads(meta_file.read_text(encoding="utf-8"))
        if not metadata.get("loaded") or not metadata.get("tables"):
            return to_json_text(
                {
                    "success": False,
                    "loaded": False,
                    "error": "No documents are currently loaded.",
                }
            )
        return to_json_text({"success": True, **metadata})
    except Exception as exc:
        return to_json_text({"success": False, "loaded": False, "error": mask_secrets(str(exc))})


@mcp.tool()
def search_uploaded_documents(query: str, max_matches_per_table: int = 25) -> str:
    """Search across all currently uploaded CSV/Excel tables for matching columns or row values.

    Args:
        query: Search keyword or phrase (case-insensitive).
        max_matches_per_table: Maximum matching rows to return per table.
    """
    meta_file = _meta_path()
    db_file = _active_db_path()
    if not meta_file.exists() or not db_file.exists():
        return to_json_text({"success": False, "error": "No documents uploaded to search."})

    needle = (query or "").strip().lower()
    if not needle:
        return to_json_text({"success": False, "error": "Search query cannot be empty."})

    try:
        metadata = json.loads(meta_file.read_text(encoding="utf-8"))
        tables = metadata.get("tables") or {}
        cap = max(1, min(int(max_matches_per_table), 100))

        conn = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True, timeout=10.0)
        results: List[Dict[str, Any]] = []
        total_row_matches = 0
        try:
            conn.execute("PRAGMA query_only = ON;")
            for tbl_name, tbl_meta in tables.items():
                safe_tbl = validate_identifier(tbl_name)
                cols = [c["column_name"] for c in tbl_meta.get("columns", [])]
                matching_columns = [c for c in cols if needle in c.lower()]

                where_clauses = [f"LOWER(CAST({validate_identifier(c)} AS TEXT)) LIKE ?" for c in cols]
                like_param = f"%{needle}%"
                matched_rows: List[Dict[str, Any]] = []
                if where_clauses:
                    sql = f"SELECT * FROM {safe_tbl} WHERE " + " OR ".join(where_clauses) + f" LIMIT {cap}"
                    cur = conn.execute(sql, [like_param] * len(where_clauses))
                    col_headers = [d[0] for d in (cur.description or [])]
                    for r in cur.fetchall():
                        matched_rows.append({k: _serialize_val(v) for k, v in zip(col_headers, r)})

                if matching_columns or matched_rows:
                    total_row_matches += len(matched_rows)
                    results.append(
                        {
                            "table_name": tbl_name,
                            "file_name": tbl_meta.get("file_name", tbl_name),
                            "matching_columns": matching_columns,
                            "row_match_count": len(matched_rows),
                            "matched_rows": matched_rows,
                        }
                    )
        finally:
            conn.close()

        return to_json_text(
            {
                "success": True,
                "query": query,
                "tables_matched": len(results),
                "total_row_matches": total_row_matches,
                "results": results,
            }
        )
    except Exception as exc:
        logger.exception("search_uploaded_documents failed")
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})


@mcp.tool()
def execute_sql_on_document(sql: str, max_rows: int = 200) -> str:
    """Validate and execute a read-only SQL query strictly against the currently uploaded document tables.

    Args:
        sql: A single read-only SELECT or WITH SQL query referencing active uploaded table(s).
        max_rows: Maximum number of rows to return (1-500).
    """
    db_file = _active_db_path()
    meta_file = _meta_path()
    if not db_file.exists() or not meta_file.exists():
        return to_json_text(
            {
                "success": False,
                "error": "Cannot execute SQL: no document has been uploaded yet.",
            }
        )

    capped_rows = max(1, min(int(max_rows), 500))
    validation = validate_sql(sql, read_only=True, max_rows=capped_rows, allow_explain=True)
    if not validation.is_valid:
        return to_json_text(
            {
                "success": False,
                "sql": sql,
                "error": f"SQL Validation Failed: {validation.reason}",
            }
        )

    start = time.perf_counter()
    try:
        conn = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True, timeout=10.0)
        try:
            conn.execute("PRAGMA query_only = ON;")
            cur = conn.execute(validation.normalized_sql)
            columns = [desc[0] for desc in (cur.description or [])]
            raw_rows = cur.fetchmany(capped_rows)
            rows = [
                {col: _serialize_val(val) for col, val in zip(columns, row)}
                for row in raw_rows
            ]
        finally:
            conn.close()

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return to_json_text(
            {
                "success": True,
                "sql": validation.normalized_sql,
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "execution_time_ms": round(elapsed_ms, 2),
                "limit_applied": validation.limit_applied,
            }
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return to_json_text(
            {
                "success": False,
                "sql": validation.normalized_sql,
                "execution_time_ms": round(elapsed_ms, 2),
                "error": mask_secrets(str(exc)),
            }
        )


@mcp.tool()
def clear_active_document() -> str:
    """Clear all currently loaded document tables and metadata."""
    removed = False
    meta = _meta_path()
    if meta.exists():
        meta.unlink()
        removed = True

    db_file = _active_db_path()
    if db_file.exists():
        conn = sqlite3.connect(db_file)
        try:
            _drop_all_tables(conn)
            conn.commit()
            removed = True
        finally:
            conn.close()
        try:
            db_file.unlink()
        except PermissionError:
            pass

    return to_json_text({"success": True, "cleared": removed})


if __name__ == "__main__":
    logger.info("Starting Document SQL MCP Server")
    mcp.run(transport="stdio")
