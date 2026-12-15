"""Centralized Multi-MCP Client managing simultaneous stdio connections to multiple MCP servers.

Uses an isolated per-server asyncio Task on a dedicated background event loop so
AnyIO cancel scopes inside stdio_client/ClientSession enter and exit cleanly in
the same task, supporting concurrent multi-server connections and dynamic tool
discovery/invocation from synchronous UI (Streamlit) or async callers.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from configuration.settings import AppSettings, MCPServerDefinition, get_settings
from utils.logger import get_logger
from utils.security import mask_secrets

logger = get_logger("multi_mcp_client")


@dataclass
class DiscoveredTool:
    """Dynamically discovered MCP tool metadata."""

    server_name: str
    tool_name: str
    qualified_name: str
    description: str
    input_schema: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "server_name": self.server_name,
            "tool_name": self.tool_name,
            "qualified_name": self.qualified_name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


@dataclass
class MCPServerStatus:
    """Live runtime status of a registered MCP server."""

    name: str
    display_name: str
    description: str
    status: str = "disconnected"  # disconnected | connecting | connected | error
    tool_count: int = 0
    tools: List[str] = field(default_factory=list)
    latency_ms: float = 0.0
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "description": self.description,
            "status": self.status,
            "tool_count": self.tool_count,
            "tools": self.tools,
            "latency_ms": round(self.latency_ms, 2),
            "error": self.error,
        }


@dataclass
class ToolCallResult:
    """Normalized result returned from calling an MCP tool."""

    success: bool
    server_name: str
    tool_name: str
    raw_text: str
    parsed_json: Any = None
    is_error: bool = False
    duration_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "server_name": self.server_name,
            "tool_name": self.tool_name,
            "raw_text": self.raw_text,
            "parsed_json": self.parsed_json,
            "is_error": self.is_error,
            "duration_ms": round(self.duration_ms, 2),
        }


@dataclass
class _ActiveServerHandle:
    definition: MCPServerDefinition
    task: asyncio.Task[None]
    stop_event: asyncio.Event
    session: ClientSession
    tools: List[DiscoveredTool]


class MultiMCPClient:
    """Centralized MCP Client managing multiple simultaneous MCP servers over stdio."""

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        server_definitions: Optional[Dict[str, MCPServerDefinition]] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._definitions: Dict[str, MCPServerDefinition] = (
            dict(server_definitions)
            if server_definitions is not None
            else self.settings.get_mcp_server_definitions()
        )
        self._statuses: Dict[str, MCPServerStatus] = {
            name: MCPServerStatus(
                name=defn.name,
                display_name=defn.display_name,
                description=defn.description,
            )
            for name, defn in self._definitions.items()
        }
        self._handles: Dict[str, _ActiveServerHandle] = {}
        self._tool_registry: Dict[str, DiscoveredTool] = {}
        self._qualified_registry: Dict[str, DiscoveredTool] = {}
        self._lock = threading.RLock()

        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, name="MultiMCPClientLoop", daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _submit(self, coro: Any, timeout: float = 45.0) -> Any:
        if not self._loop.is_running():
            raise RuntimeError("MultiMCPClient event loop is not running.")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=timeout)

    def refresh_definitions(self, settings: Optional[AppSettings] = None) -> None:
        """Reload server definitions (e.g., after database configuration changes)."""
        if settings is not None:
            self.settings = settings
        new_defs = self.settings.get_mcp_server_definitions()
        with self._lock:
            self._definitions = new_defs
            for name, defn in new_defs.items():
                if name not in self._statuses:
                    self._statuses[name] = MCPServerStatus(
                        name=defn.name,
                        display_name=defn.display_name,
                        description=defn.description,
                    )

    def _rebuild_tool_registry(self) -> None:
        with self._lock:
            bare: Dict[str, DiscoveredTool] = {}
            qualified: Dict[str, DiscoveredTool] = {}
            for server_name, handle in self._handles.items():
                for tool in handle.tools:
                    qualified[tool.qualified_name] = tool
                    # Bare tool_name resolves directly unless duplicate across servers
                    if tool.tool_name not in bare:
                        bare[tool.tool_name] = tool
            self._tool_registry = bare
            self._qualified_registry = qualified

    async def _connect_server_async(self, server_name: str, timeout: float = 45.0) -> MCPServerStatus:
        if server_name not in self._definitions:
            raise KeyError(f"Unknown MCP server '{server_name}'. Registered: {list(self._definitions)}")

        if server_name in self._handles:
            return self._statuses[server_name]

        defn = self._definitions[server_name]
        self._statuses[server_name].status = "connecting"
        self._statuses[server_name].error = ""

        ready_future: asyncio.Future[_ActiveServerHandle] = self._loop.create_future()
        stop_event = asyncio.Event()
        start_time = time.perf_counter()

        async def _server_runner() -> None:
            merged_env = {**os.environ, **defn.env}
            params = StdioServerParameters(
                command=defn.command,
                args=defn.full_args(),
                env=merged_env,
                cwd=str(self.settings.project_root),
            )
            try:
                async with stdio_client(params) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        list_resp = await session.list_tools()
                        discovered: List[DiscoveredTool] = []
                        for t in list_resp.tools:
                            schema = getattr(t, "input_schema", None)
                            if schema is None:
                                schema = getattr(t, "inputSchema", {}) or {}
                            discovered.append(
                                DiscoveredTool(
                                    server_name=server_name,
                                    tool_name=t.name,
                                    qualified_name=f"{server_name}__{t.name}",
                                    description=t.description or "",
                                    input_schema=dict(schema) if isinstance(schema, dict) else {},
                                )
                            )
                        handle = _ActiveServerHandle(
                            definition=defn,
                            task=asyncio.current_task(),  # type: ignore[arg-type]
                            stop_event=stop_event,
                            session=session,
                            tools=discovered,
                        )
                        if not ready_future.done():
                            ready_future.set_result(handle)
                        await stop_event.wait()
            except BaseException as exc:
                if not ready_future.done():
                    ready_future.set_exception(exc)
                else:
                    logger.warning("MCP server '%s' exited: %s", server_name, mask_secrets(str(exc)))

        task = asyncio.create_task(_server_runner(), name=f"mcp_server_{server_name}")
        try:
            handle = await asyncio.wait_for(ready_future, timeout=timeout)
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            with self._lock:
                self._handles[server_name] = handle
                self._statuses[server_name] = MCPServerStatus(
                    name=defn.name,
                    display_name=defn.display_name,
                    description=defn.description,
                    status="connected",
                    tool_count=len(handle.tools),
                    tools=[t.tool_name for t in handle.tools],
                    latency_ms=elapsed_ms,
                    error="",
                )
            self._rebuild_tool_registry()
            logger.info(
                "Connected to MCP server '%s' (%d tools in %.1f ms)",
                server_name,
                len(handle.tools),
                elapsed_ms,
            )
            return self._statuses[server_name]
        except Exception as exc:
            stop_event.set()
            if not task.done():
                task.cancel()
                try:
                    await task
                except BaseException:
                    pass
            err_msg = mask_secrets(str(exc) or exc.__class__.__name__)
            with self._lock:
                self._statuses[server_name] = MCPServerStatus(
                    name=defn.name,
                    display_name=defn.display_name,
                    description=defn.description,
                    status="error",
                    tool_count=0,
                    tools=[],
                    latency_ms=(time.perf_counter() - start_time) * 1000.0,
                    error=err_msg,
                )
            logger.error("Failed to connect MCP server '%s': %s", server_name, err_msg)
            return self._statuses[server_name]

    async def _disconnect_server_async(self, server_name: str) -> MCPServerStatus:
        with self._lock:
            handle = self._handles.pop(server_name, None)
            defn = self._definitions.get(server_name)
        if handle is not None:
            handle.stop_event.set()
            try:
                await asyncio.wait_for(handle.task, timeout=5.0)
            except Exception:
                handle.task.cancel()
                try:
                    await handle.task
                except BaseException:
                    pass
        self._rebuild_tool_registry()
        if defn is not None:
            self._statuses[server_name] = MCPServerStatus(
                name=defn.name,
                display_name=defn.display_name,
                description=defn.description,
                status="disconnected",
            )
            return self._statuses[server_name]
        raise KeyError(f"Unknown MCP server '{server_name}'.")

    async def _connect_many_async(self, server_names: Optional[List[str]] = None) -> Dict[str, MCPServerStatus]:
        targets = server_names or list(self._definitions.keys())
        await asyncio.gather(*(self._connect_server_async(name) for name in targets))
        return dict(self._statuses)

    async def _disconnect_all_async(self) -> None:
        names = list(self._handles.keys())
        if names:
            await asyncio.gather(*(self._disconnect_server_async(name) for name in names), return_exceptions=True)

    def connect_server(self, server_name: str, timeout: float = 45.0) -> MCPServerStatus:
        """Connect to a single MCP server synchronously."""
        return self._submit(self._connect_server_async(server_name, timeout=timeout), timeout=timeout + 10.0)

    def disconnect_server(self, server_name: str) -> MCPServerStatus:
        """Disconnect a single MCP server synchronously."""
        return self._submit(self._disconnect_server_async(server_name), timeout=10.0)

    def reconnect_server(self, server_name: str, timeout: float = 45.0) -> MCPServerStatus:
        """Disconnect and reconnect a server (useful after DB config updates)."""
        self.disconnect_server(server_name)
        return self.connect_server(server_name, timeout=timeout)

    def connect_all(self, server_names: Optional[List[str]] = None) -> Dict[str, MCPServerStatus]:
        """Connect to all registered (or specified) MCP servers simultaneously."""
        return self._submit(self._connect_many_async(server_names), timeout=60.0)

    def disconnect_all(self) -> None:
        """Disconnect all connected MCP servers."""
        self._submit(self._disconnect_all_async(), timeout=15.0)

    def close(self) -> None:
        """Disconnect all servers and shut down the background asyncio loop."""
        try:
            if self._loop.is_running():
                self.disconnect_all()
                self._loop.call_soon_threadsafe(self._loop.stop)
                self._thread.join(timeout=3.0)
        except Exception as exc:
            logger.debug("Error during MultiMCPClient close: %s", exc)

    def get_server_statuses(self) -> Dict[str, MCPServerStatus]:
        """Return current statuses for all registered MCP servers."""
        with self._lock:
            return dict(self._statuses)

    def list_discovered_tools(self, server_name: Optional[str] = None) -> List[DiscoveredTool]:
        """Dynamically list all tools discovered across connected MCP servers."""
        with self._lock:
            tools = list(self._qualified_registry.values())
        if server_name:
            return [t for t in tools if t.server_name == server_name]
        return tools

    def resolve_tool(self, tool_name: str) -> Optional[DiscoveredTool]:
        """Resolve either a bare tool name or a server-qualified name (`server__tool`)."""
        with self._lock:
            if tool_name in self._qualified_registry:
                return self._qualified_registry[tool_name]
            return self._tool_registry.get(tool_name)

    async def _call_tool_async(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> ToolCallResult:
        tool_meta = self.resolve_tool(tool_name)
        if tool_meta is None:
            return ToolCallResult(
                success=False,
                server_name="unknown",
                tool_name=tool_name,
                raw_text=json.dumps(
                    {
                        "success": False,
                        "error": f"Tool '{tool_name}' is not available in any connected MCP server.",
                    }
                ),
                is_error=True,
            )

        with self._lock:
            handle = self._handles.get(tool_meta.server_name)
        if handle is None:
            return ToolCallResult(
                success=False,
                server_name=tool_meta.server_name,
                tool_name=tool_meta.tool_name,
                raw_text=json.dumps({"success": False, "error": f"Server '{tool_meta.server_name}' is disconnected."}),
                is_error=True,
            )

        start = time.perf_counter()
        try:
            result = await asyncio.wait_for(
                handle.session.call_tool(tool_meta.tool_name, arguments=arguments or {}),
                timeout=timeout,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            is_err = bool(getattr(result, "is_error", getattr(result, "isError", False)))

            text_parts: List[str] = []
            for block in getattr(result, "content", []) or []:
                text_val = getattr(block, "text", None)
                if text_val is not None:
                    text_parts.append(text_val)
                else:
                    text_parts.append(str(block))
            raw_text = "\n".join(text_parts).strip()

            parsed_json = None
            if raw_text:
                try:
                    parsed_json = json.loads(raw_text)
                except json.JSONDecodeError:
                    parsed_json = None

            if not is_err and isinstance(parsed_json, dict) and parsed_json.get("success") is False:
                # Tool returned structured failure JSON
                pass

            return ToolCallResult(
                success=not is_err,
                server_name=tool_meta.server_name,
                tool_name=tool_meta.tool_name,
                raw_text=raw_text,
                parsed_json=parsed_json,
                is_error=is_err,
                duration_ms=elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            err_text = mask_secrets(str(exc) or exc.__class__.__name__)
            return ToolCallResult(
                success=False,
                server_name=tool_meta.server_name,
                tool_name=tool_meta.tool_name,
                raw_text=json.dumps({"success": False, "error": err_text}),
                parsed_json={"success": False, "error": err_text},
                is_error=True,
                duration_ms=elapsed_ms,
            )

    def call_tool(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> ToolCallResult:
        """Dynamically invoke any discovered MCP tool synchronously."""
        return self._submit(
            self._call_tool_async(tool_name, arguments=arguments, timeout=timeout),
            timeout=timeout + 5.0,
        )
