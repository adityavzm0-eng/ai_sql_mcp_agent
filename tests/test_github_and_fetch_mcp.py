"""Independent integration tests for GitHub and Fetch MCP Servers (offline-safe + live)."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_client.client import MultiMCPClient


def test_github_mcp_server_independently():
    client = MultiMCPClient()
    try:
        status = client.connect_server("github")
        assert status.status == "connected", f"Connection failed: {status.error}"
        assert status.tool_count >= 4

        # Validation check: missing owner/repo returns structured error cleanly
        err_res = client.call_tool("gh_get_repo_info", {"owner": "", "repo": ""})
        assert err_res.parsed_json["success"] is False
        assert "owner" in err_res.parsed_json["error"].lower()
    finally:
        client.close()


def test_fetch_mcp_server_independently():
    client = MultiMCPClient()
    try:
        status = client.connect_server("fetch")
        assert status.status == "connected", f"Connection failed: {status.error}"
        assert status.tool_count >= 3

        domains_res = client.call_tool("fetch_list_allowed_domains")
        assert domains_res.parsed_json["success"] is True
        assert "sqlite.org" in domains_res.parsed_json["allowed_domains"]

        # Verify SSRF / disallowed domain protection
        blocked_local = client.call_tool("fetch_url", {"url": "http://127.0.0.1:8080/secret"})
        assert blocked_local.parsed_json["success"] is False

        blocked_domain = client.call_tool("fetch_url", {"url": "https://unapproved-example-domain.invalid/doc"})
        assert blocked_domain.parsed_json["success"] is False
        assert "allowlist" in blocked_domain.parsed_json["error"].lower()
    finally:
        client.close()
