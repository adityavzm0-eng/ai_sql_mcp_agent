"""Independent integration test for Database MCP Server via stdio."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_client.client import MultiMCPClient


def test_database_mcp_server_independently():
    client = MultiMCPClient()
    try:
        status = client.connect_server("database")
        assert status.status == "connected", f"Connection failed: {status.error}"
        assert status.tool_count >= 5

        tables_res = client.call_tool("db_list_tables")
        assert tables_res.success is True
        assert tables_res.parsed_json["success"] is True
        table_names = {t["table_name"] for t in tables_res.parsed_json["tables"]}
        assert {"regions", "customers", "products", "orders", "order_items"}.issubset(table_names)

        schema_res = client.call_tool("db_get_schema", {"table_name": "orders"})
        assert schema_res.parsed_json["success"] is True
        col_names = {c["name"] for c in schema_res.parsed_json["schema"]["columns"]}
        assert {"order_id", "customer_id", "order_date", "status"}.issubset(col_names)

        exec_res = client.call_tool(
            "db_execute_sql",
            {"sql": "SELECT segment, COUNT(*) AS cnt FROM customers GROUP BY segment ORDER BY cnt DESC"},
        )
        assert exec_res.parsed_json["success"] is True
        assert exec_res.parsed_json["row_count"] >= 2

        # Verify read-only block via MCP
        blocked_res = client.call_tool("db_execute_sql", {"sql": "DROP TABLE customers"})
        assert blocked_res.parsed_json["success"] is False
        assert "SQL Validation Failed" in blocked_res.parsed_json["error"]

        explain_res = client.call_tool("db_explain_structure")
        assert explain_res.parsed_json["success"] is True
        assert "customers.region_id -> regions.region_id" in explain_res.parsed_json["structure_summary"]
    finally:
        client.close()
