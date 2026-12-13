"""Shared helper for MCP SDK compatibility and JSON formatting across servers."""

from __future__ import annotations

import json
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # Fallback for mcp v1.x
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[no-redef]


def create_mcp_server(name: str, instructions: str) -> MCPServer:
    """Instantiate an MCPServer with consistent metadata."""
    return MCPServer(name=name, instructions=instructions)


def to_json_text(payload: Any) -> str:
    """Serialize tool output deterministically to UTF-8 JSON."""
    return json.dumps(payload, indent=2, default=str, ensure_ascii=False)
