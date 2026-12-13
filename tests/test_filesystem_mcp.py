"""Independent integration test for Filesystem MCP Server via stdio."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_client.client import MultiMCPClient


def test_filesystem_mcp_server_independently():
    client = MultiMCPClient()
    try:
        status = client.connect_server("filesystem")
        assert status.status == "connected", f"Connection failed: {status.error}"

        list_res = client.call_tool("fs_list_data_files")
        assert list_res.parsed_json["success"] is True
        names = {f["name"] for f in list_res.parsed_json["files"]}
        assert "quarterly_sales_metrics.csv" in names
        assert "regional_targets.xlsx" in names

        csv_res = client.call_tool("fs_read_csv", {"file_path": "quarterly_sales_metrics.csv", "max_rows": 10})
        assert csv_res.parsed_json["success"] is True
        assert "revenue" in csv_res.parsed_json["columns"]

        xlsx_res = client.call_tool("fs_read_excel", {"file_path": "regional_targets.xlsx", "sheet_name": "Department_Budgets"})
        assert xlsx_res.parsed_json["success"] is True
        assert "Department_Budgets" in xlsx_res.parsed_json["available_sheets"]

        cols_res = client.call_tool("fs_extract_columns", {"file_path": "quarterly_sales_metrics.csv"})
        assert cols_res.parsed_json["success"] is True
        assert len(cols_res.parsed_json["columns"]) == 6

        analysis_res = client.call_tool("fs_analyze_dataset", {"file_path": "quarterly_sales_metrics.csv"})
        assert analysis_res.parsed_json["success"] is True
        assert "revenue" in analysis_res.parsed_json["numeric_summary"]

        # Verify path traversal is blocked
        traversal_res = client.call_tool("fs_read_csv", {"file_path": "../../.env"})
        assert traversal_res.parsed_json["success"] is False
        assert "Access denied" in traversal_res.parsed_json["error"]
    finally:
        client.close()
