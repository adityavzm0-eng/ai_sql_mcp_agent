"""Independent integration test for Sequential Thinking MCP Server via stdio."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_client.client import MultiMCPClient


def test_sequential_thinking_mcp_server_independently():
    client = MultiMCPClient()
    try:
        status = client.connect_server("sequential_thinking")
        assert status.status == "connected", f"Connection failed: {status.error}"

        plan_res = client.call_tool(
            "seq_plan_sql_workflow",
            {"question": "Compare top 5 products by revenue across regions", "schema_hint": "orders, order_items, products"},
        )
        assert plan_res.parsed_json["success"] is True
        assert len(plan_res.parsed_json["recommended_steps"]) == 5

        reset_res = client.call_tool("seq_reset_reasoning_chain")
        assert reset_res.parsed_json["success"] is True

        rec_res = client.call_tool(
            "seq_record_thought",
            {"step_number": 1, "title": "Identify Tables", "thought": "Use orders, order_items, products.", "next_step_needed": True, "total_steps": 3},
        )
        assert rec_res.parsed_json["success"] is True
        assert rec_res.parsed_json["chain_length"] == 1

        chain_res = client.call_tool("seq_get_reasoning_chain")
        assert chain_res.parsed_json["chain_length"] == 1
    finally:
        client.close()
