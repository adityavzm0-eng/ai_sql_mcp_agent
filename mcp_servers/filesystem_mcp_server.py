"""Independent Filesystem MCP Server (stdio transport).

Provides sandboxed read-only access to CSV and Excel datasets, column metadata
extraction, and exploratory statistical dataset analysis.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from configuration.settings import SecurityConfig
from database.sample_db import ensure_sample_data_files
from mcp_servers._common import create_mcp_server, to_json_text
from utils.logger import get_logger
from utils.security import validate_safe_path

logger = get_logger("filesystem_mcp_server")

mcp = create_mcp_server(
    name="filesystem-mcp-server",
    instructions=(
        "Filesystem MCP Server for listing, reading, inspecting columns, and analyzing "
        "CSV and Excel datasets within permitted workspace data directories."
    ),
)

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def _allowed_dirs() -> List[Path]:
    sec = SecurityConfig()
    dirs = sec.resolved_allowed_dirs()
    # Ensure demo sample files exist in sample_data if present in allowed dirs
    for d in dirs:
        if d.name == "sample_data":
            ensure_sample_data_files(d)
    return dirs


def _load_dataframe(file_path: str, sheet_name: str = "") -> tuple[Path, pd.DataFrame, List[str]]:
    resolved = validate_safe_path(file_path, _allowed_dirs())
    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    suffix = resolved.suffix.lower()
    if suffix == ".csv":
        df = pd.read_csv(resolved)
        return resolved, df, []
    if suffix in {".xlsx", ".xls"}:
        excel = pd.ExcelFile(resolved)
        sheets = list(excel.sheet_names)
        target_sheet = sheet_name.strip() or sheets[0]
        if target_sheet not in sheets:
            raise ValueError(f"Sheet '{target_sheet}' not found. Available sheets: {sheets}")
        df = excel.parse(target_sheet)
        return resolved, df, sheets
    raise ValueError(f"Unsupported file format '{suffix}'. Supported: .csv, .xlsx, .xls")


def _df_records_safe(df: pd.DataFrame) -> List[Dict[str, Any]]:
    clean = df.where(pd.notnull(df), None)
    records = clean.to_dict(orient="records")
    serialized: List[Dict[str, Any]] = []
    for rec in records:
        serialized.append(
            {
                str(k): (v if v is None or isinstance(v, (str, int, float, bool)) else str(v))
                for k, v in rec.items()
            }
        )
    return serialized


@mcp.tool()
def fs_list_data_files(subdirectory: str = "") -> str:
    """List permitted CSV and Excel dataset files inside allowed data directories.

    Args:
        subdirectory: Optional relative subdirectory filter.
    """
    try:
        dirs = _allowed_dirs()
        files: List[Dict[str, Any]] = []
        for base in dirs:
            search_root = validate_safe_path(base / subdirectory, dirs) if subdirectory.strip() else base
            if not search_root.exists():
                continue
            for item in sorted(search_root.rglob("*")):
                if item.is_file() and item.suffix.lower() in SUPPORTED_EXTENSIONS:
                    files.append(
                        {
                            "name": item.name,
                            "relative_path": str(item.relative_to(base)),
                            "root_dir": base.name,
                            "extension": item.suffix.lower(),
                            "size_bytes": item.stat().st_size,
                        }
                    )
        return to_json_text({"success": True, "file_count": len(files), "files": files})
    except Exception as exc:
        logger.exception("fs_list_data_files failed")
        return to_json_text({"success": False, "error": str(exc)})


@mcp.tool()
def fs_read_csv(file_path: str, max_rows: int = 50) -> str:
    """Read a CSV file safely and return shape, columns, and preview rows.

    Args:
        file_path: File name or path inside permitted data directories.
        max_rows: Maximum preview rows to return (1-500).
    """
    try:
        resolved = validate_safe_path(file_path, _allowed_dirs())
        if resolved.suffix.lower() != ".csv":
            raise ValueError(f"Expected a .csv file, got '{resolved.suffix}'.")
        df = pd.read_csv(resolved)
        limit = max(1, min(int(max_rows), 500))
        return to_json_text(
            {
                "success": True,
                "file": resolved.name,
                "row_count": int(len(df)),
                "column_count": int(len(df.columns)),
                "columns": [str(c) for c in df.columns],
                "rows": _df_records_safe(df.head(limit)),
            }
        )
    except Exception as exc:
        logger.exception("fs_read_csv failed")
        return to_json_text({"success": False, "error": str(exc)})


@mcp.tool()
def fs_read_excel(file_path: str, sheet_name: str = "", max_rows: int = 50) -> str:
    """Read an Excel (.xlsx/.xls) file safely and return sheet names, columns, and rows.

    Args:
        file_path: Excel file name or path inside permitted data directories.
        sheet_name: Optional sheet name (defaults to the first sheet).
        max_rows: Maximum preview rows to return (1-500).
    """
    try:
        resolved, df, sheets = _load_dataframe(file_path, sheet_name=sheet_name)
        if resolved.suffix.lower() not in {".xlsx", ".xls"}:
            raise ValueError(f"Expected an Excel file (.xlsx/.xls), got '{resolved.suffix}'.")
        limit = max(1, min(int(max_rows), 500))
        return to_json_text(
            {
                "success": True,
                "file": resolved.name,
                "available_sheets": sheets,
                "active_sheet": sheet_name.strip() or (sheets[0] if sheets else ""),
                "row_count": int(len(df)),
                "column_count": int(len(df.columns)),
                "columns": [str(c) for c in df.columns],
                "rows": _df_records_safe(df.head(limit)),
            }
        )
    except Exception as exc:
        logger.exception("fs_read_excel failed")
        return to_json_text({"success": False, "error": str(exc)})


@mcp.tool()
def fs_extract_columns(file_path: str, sheet_name: str = "") -> str:
    """Extract detailed column metadata (dtype, null count, unique count, sample values) from CSV or Excel.

    Args:
        file_path: Dataset file path inside permitted directories.
        sheet_name: Optional Excel sheet name.
    """
    try:
        resolved, df, sheets = _load_dataframe(file_path, sheet_name=sheet_name)
        col_info = []
        for col in df.columns:
            series = df[col]
            samples = [
                (v if isinstance(v, (str, int, float, bool)) else str(v))
                for v in series.dropna().head(3).tolist()
            ]
            col_info.append(
                {
                    "name": str(col),
                    "dtype": str(series.dtype),
                    "non_null_count": int(series.notnull().sum()),
                    "null_count": int(series.isnull().sum()),
                    "unique_count": int(series.nunique(dropna=True)),
                    "sample_values": samples,
                }
            )
        return to_json_text(
            {
                "success": True,
                "file": resolved.name,
                "sheets": sheets,
                "row_count": int(len(df)),
                "columns": col_info,
            }
        )
    except Exception as exc:
        logger.exception("fs_extract_columns failed")
        return to_json_text({"success": False, "error": str(exc)})


@mcp.tool()
def fs_analyze_dataset(file_path: str, sheet_name: str = "") -> str:
    """Perform exploratory analysis on a CSV or Excel dataset (summary stats, missing values, top categories).

    Args:
        file_path: Dataset file path inside permitted directories.
        sheet_name: Optional Excel sheet name.
    """
    try:
        resolved, df, sheets = _load_dataframe(file_path, sheet_name=sheet_name)
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        categorical_cols = df.select_dtypes(exclude="number").columns.tolist()

        numeric_summary: Dict[str, Any] = {}
        for col in numeric_cols:
            s = df[col].dropna()
            if len(s) > 0:
                numeric_summary[str(col)] = {
                    "min": float(s.min()),
                    "max": float(s.max()),
                    "mean": round(float(s.mean()), 4),
                    "median": round(float(s.median()), 4),
                    "sum": round(float(s.sum()), 4),
                }

        categorical_summary: Dict[str, Any] = {}
        for col in categorical_cols[:10]:
            vc = df[col].dropna().astype(str).value_counts().head(5)
            categorical_summary[str(col)] = {str(k): int(v) for k, v in vc.items()}

        return to_json_text(
            {
                "success": True,
                "file": resolved.name,
                "sheets": sheets,
                "shape": {"rows": int(df.shape[0]), "columns": int(df.shape[1])},
                "duplicate_rows": int(df.duplicated().sum()),
                "missing_values": {str(k): int(v) for k, v in df.isnull().sum().items() if int(v) > 0},
                "numeric_summary": numeric_summary,
                "categorical_top_values": categorical_summary,
            }
        )
    except Exception as exc:
        logger.exception("fs_analyze_dataset failed")
        return to_json_text({"success": False, "error": str(exc)})


if __name__ == "__main__":
    logger.info("Starting Filesystem MCP Server (ALLOWED_DATA_DIRS=%s)", os.getenv("ALLOWED_DATA_DIRS", ""))
    mcp.run(transport="stdio")
