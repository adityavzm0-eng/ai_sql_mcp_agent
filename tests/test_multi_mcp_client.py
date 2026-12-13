"""Test connecting all 5 MCP servers simultaneously and discovering tools dynamically."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_client.client import MultiMCPClient


def test_simultaneous_multi_mcp_connections():
    client = MultiMCPClient()
    try:
        statuses = client.connect_all()
        assert set(statuses.keys()) == {"database", "filesystem", "github", "sequential_thinking", "fetch"}
        for name, status in statuses.items():
            assert status.status == "connected", f"Server {name} failed: {status.error}"
            assert status.tool_count > 0, f"Server {name} returned 0 tools"

        discovered = client.list_discovered_tools()
        assert len(discovered) >= 20

        # Dynamically invoke tools across multiple servers in the same active session
        seq = client.call_tool("seq_plan_sql_workflow", {"question": "Top customers by total spend"})
        db = client.call_tool("db_list_tables")
        fs = client.call_tool("fs_list_data_files")
        fetch = client.call_tool("fetch_list_allowed_domains")

        assert seq.parsed_json["success"] is True
        assert db.parsed_json["success"] is True
        assert fs.parsed_json["success"] is True
        assert fetch.parsed_json["success"] is True

        # Test selective disconnect & reconnect without affecting other servers
        disc_status = client.disconnect_server("github")
        assert disc_status.status == "disconnected"
        assert client.get_server_statuses()["database"].status == "connected"

        reconn_status = client.reconnect_server("github")
        assert reconn_status.status == "connected"
    finally:
        client.close()
