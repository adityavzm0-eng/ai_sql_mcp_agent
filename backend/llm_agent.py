"""Google Gemini + LangChain + Multi-MCP dynamic tool-calling SQL agent."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field, create_model

from configuration.settings import AppSettings, get_settings
from mcp_client.client import DiscoveredTool, MultiMCPClient
from prompts.system_prompts import (
    DOCUMENT_SQL_SYSTEM_PROMPT,
    SQL_ERROR_RECOVERY_PROMPT,
    SQL_EXPLANATION_PROMPT,
    SYSTEM_AGENT_PROMPT,
)
from utils.logger import get_logger
from utils.security import mask_secrets

logger = get_logger("llm_agent")

_JSON_TYPE_MAP: Dict[str, Any] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


@dataclass
class ToolExecutionTrace:
    """Trace record for one dynamic MCP tool call made by Gemini."""

    server_name: str
    tool_name: str
    arguments: Dict[str, Any]
    success: bool
    duration_ms: float
    output_preview: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "server_name": self.server_name,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "success": self.success,
            "duration_ms": round(self.duration_ms, 2),
            "output_preview": self.output_preview,
        }


@dataclass
class AgentResponse:
    """Structured response returned by GeminiMCPAgent for UI rendering and history."""

    success: bool
    answer: str
    sql_query: str = ""
    sql_explanation: str = ""
    columns: List[str] = field(default_factory=list)
    rows: List[Dict[str, Any]] = field(default_factory=list)
    row_count: int = 0
    execution_time_ms: float = 0.0
    tool_traces: List[ToolExecutionTrace] = field(default_factory=list)
    error: str = ""


def _build_args_model(tool: DiscoveredTool) -> type[BaseModel]:
    """Dynamically build a Pydantic args_schema from an MCP tool's JSON Schema."""
    schema = tool.input_schema or {}
    properties: Dict[str, Any] = schema.get("properties", {}) if isinstance(schema, dict) else {}
    required_fields = set(schema.get("required", []) if isinstance(schema, dict) else [])

    fields_spec: Dict[str, Tuple[Any, Any]] = {}
    for prop_name, prop_meta in properties.items():
        if not isinstance(prop_meta, dict):
            fields_spec[prop_name] = (Optional[str], Field(default=None))
            continue

        json_type = prop_meta.get("type", "string")
        py_type = _JSON_TYPE_MAP.get(json_type, Any)
        description = str(prop_meta.get("description", "") or "")
        has_default = "default" in prop_meta

        if prop_name in required_fields and not has_default:
            fields_spec[prop_name] = (py_type, Field(..., description=description))
        else:
            default_val = prop_meta.get("default", None)
            fields_spec[prop_name] = (Optional[py_type], Field(default=default_val, description=description))

    model_name = re.sub(r"[^A-Za-z0-9_]", "_", f"{tool.qualified_name}_Args")
    return create_model(model_name, **fields_spec)  # type: ignore[call-overload]


def _extract_text_content(content: Any) -> str:
    """Normalize LangChain AIMessage.content (str or list of parts) into a string."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "\n".join(p for p in parts if p).strip()
    return str(content or "").strip()


def _extract_sql_block(text: str) -> str:
    """Extract the first ```sql ... ``` fenced block from markdown text."""
    if not text:
        return ""
    match = re.search(r"```sql\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


class GeminiMCPAgent:
    """Connects Google Gemini LLM to MultiMCPClient via dynamic LangChain tool calling."""

    def __init__(
        self,
        mcp_client: MultiMCPClient,
        settings: Optional[AppSettings] = None,
        max_iterations: int = 10,
    ) -> None:
        self.mcp_client = mcp_client
        self.settings = settings or get_settings()
        self.max_iterations = max_iterations

    def _create_llm(self, api_key: Optional[str] = None, model: Optional[str] = None) -> ChatGoogleGenerativeAI:
        key = (api_key or self.settings.gemini.api_key).strip()
        if not key or key == "your_gemini_api_key_here":
            raise ValueError(
                "Gemini API key is not configured. Set GEMINI_API_KEY in .env or enter it in the sidebar."
            )
        chosen_model = (model or self.settings.gemini.model).strip()
        return ChatGoogleGenerativeAI(
            model=chosen_model,
            google_api_key=key,
            temperature=self.settings.gemini.temperature,
            request_timeout=30,
        )

    def build_dynamic_tools(
        self,
        traces: List[ToolExecutionTrace],
        captured_sql_state: Dict[str, Any],
    ) -> List[StructuredTool]:
        """Discover all active MCP tools dynamically and wrap them as LangChain StructuredTools."""
        discovered = self.mcp_client.list_discovered_tools()
        lc_tools: List[StructuredTool] = []

        for tool_meta in discovered:
            args_model = _build_args_model(tool_meta)

            def _make_runner(meta: DiscoveredTool):
                def _run_tool(**kwargs: Any) -> str:
                    clean_args = {k: v for k, v in kwargs.items() if v is not None}
                    result = self.mcp_client.call_tool(meta.qualified_name, arguments=clean_args)

                    preview = result.raw_text[:400] + ("..." if len(result.raw_text) > 400 else "")
                    parsed = result.parsed_json
                    tool_succeeded = result.success and not (
                        isinstance(parsed, dict) and parsed.get("success") is False
                    )

                    traces.append(
                        ToolExecutionTrace(
                            server_name=result.server_name,
                            tool_name=result.tool_name,
                            arguments=clean_args,
                            success=tool_succeeded,
                            duration_ms=result.duration_ms,
                            output_preview=preview,
                        )
                    )

                    # Dynamically capture tabular SQL results if returned by any tool
                    if isinstance(parsed, dict) and "sql" in parsed and "rows" in parsed and parsed.get("success"):
                        captured_sql_state["sql_query"] = str(parsed.get("sql", ""))
                        captured_sql_state["columns"] = list(parsed.get("columns", []))
                        captured_sql_state["rows"] = list(parsed.get("rows", []))
                        captured_sql_state["row_count"] = int(parsed.get("row_count", len(captured_sql_state["rows"])))
                        captured_sql_state["execution_time_ms"] = float(parsed.get("execution_time_ms", result.duration_ms))
                    elif isinstance(parsed, dict) and "sql" in parsed and parsed.get("sql") and not captured_sql_state.get("sql_query"):
                        captured_sql_state["sql_query"] = str(parsed["sql"])

                    return result.raw_text or json.dumps({"success": result.success})

                return _run_tool

            desc = f"[{tool_meta.server_name} MCP] {tool_meta.description}".strip()
            lc_tools.append(
                StructuredTool.from_function(
                    func=_make_runner(tool_meta),
                    name=tool_meta.qualified_name,
                    description=desc[:1024],
                    args_schema=args_model,
                )
            )
        return lc_tools

    def run_question(
        self,
        question: str,
        chat_history: Optional[List[Dict[str, str]]] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        system_prompt_override: Optional[str] = None,
    ) -> AgentResponse:
        """Process a natural-language question through Gemini + dynamic MCP tool calling."""
        if not question or not question.strip():
            return AgentResponse(success=False, answer="", error="Please enter a non-empty question.")

        traces: List[ToolExecutionTrace] = []
        captured_sql_state: Dict[str, Any] = {}

        try:
            llm = self._create_llm(api_key=api_key, model=model)
            lc_tools = self.build_dynamic_tools(traces, captured_sql_state)

            if not lc_tools:
                return AgentResponse(
                    success=False,
                    answer="",
                    error="No MCP tools are currently available. Please connect at least one MCP server.",
                )

            llm_with_tools = llm.bind_tools(lc_tools)
            tool_map = {t.name: t for t in lc_tools}

            sys_prompt = system_prompt_override or SYSTEM_AGENT_PROMPT
            messages: List[BaseMessage] = [SystemMessage(content=sys_prompt)]
            for turn in (chat_history or [])[-8:]:
                role = turn.get("role", "user")
                content = turn.get("content", "")
                if not content:
                    continue
                if role == "assistant":
                    messages.append(AIMessage(content=content))
                else:
                    messages.append(HumanMessage(content=content))
            messages.append(HumanMessage(content=question.strip()))

            final_text = ""
            for step in range(self.max_iterations):
                ai_msg = llm_with_tools.invoke(messages)
                messages.append(ai_msg)

                tool_calls = getattr(ai_msg, "tool_calls", None) or []
                if not tool_calls:
                    final_text = _extract_text_content(ai_msg.content)
                    break

                for tc in tool_calls:
                    tc_name = tc.get("name", "")
                    tc_args = tc.get("args", {}) or {}
                    tc_id = tc.get("id") or f"call_{step}_{tc_name}"

                    tool_obj = tool_map.get(tc_name)
                    if tool_obj is None:
                        tool_output = json.dumps(
                            {"success": False, "error": f"Unknown tool '{tc_name}'."}
                        )
                    else:
                        try:
                            tool_output = str(tool_obj.invoke(tc_args))
                        except Exception as tool_exc:
                            tool_output = json.dumps(
                                {"success": False, "error": mask_secrets(str(tool_exc))}
                            )

                    messages.append(ToolMessage(content=tool_output, tool_call_id=tc_id))
            else:
                final_text = (
                    "Reached maximum reasoning iterations. Partial results are shown below."
                )

            sql_query = captured_sql_state.get("sql_query") or _extract_sql_block(final_text)
            return AgentResponse(
                success=True,
                answer=final_text,
                sql_query=sql_query,
                sql_explanation=final_text,
                columns=captured_sql_state.get("columns", []),
                rows=captured_sql_state.get("rows", []),
                row_count=captured_sql_state.get("row_count", 0),
                execution_time_ms=captured_sql_state.get("execution_time_ms", 0.0),
                tool_traces=traces,
            )
        except Exception as exc:
            err_msg = mask_secrets(str(exc) or exc.__class__.__name__)
            logger.exception("GeminiMCPAgent.run_question failed: %s", err_msg)
            return AgentResponse(
                success=False,
                answer="",
                sql_query=captured_sql_state.get("sql_query", ""),
                columns=captured_sql_state.get("columns", []),
                rows=captured_sql_state.get("rows", []),
                row_count=captured_sql_state.get("row_count", 0),
                execution_time_ms=captured_sql_state.get("execution_time_ms", 0.0),
                tool_traces=traces,
                error=err_msg,
            )

    def run_document_question(
        self,
        question: str,
        chat_history: Optional[List[Dict[str, str]]] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> AgentResponse:
        """Run a question strictly against the currently uploaded CSV/Excel document via MCP."""
        if not question or not question.strip():
            return AgentResponse(success=False, answer="", error="Please enter a question.")

        schema_res = self.mcp_client.call_tool("get_active_schema")
        schema_data = schema_res.parsed_json if isinstance(schema_res.parsed_json, dict) else {}
        if not schema_data.get("loaded"):
            return AgentResponse(
                success=False,
                answer="",
                error="No document uploaded. Please upload a CSV or Excel file first before asking questions.",
            )

        tables_payload = schema_data.get("tables") or {}
        compact_tables = {}
        for tbl_name, tbl_info in tables_payload.items():
            compact_tables[tbl_name] = {
                "file_name": tbl_info.get("file_name"),
                "table_name": tbl_name,
                "active_sheet": tbl_info.get("active_sheet", ""),
                "row_count": tbl_info.get("row_count", 0),
                "columns": tbl_info.get("columns", []),
                "sample_rows": (tbl_info.get("sample_rows") or [])[:3],
            }

        schema_summary = json.dumps(
            {
                "file_count": schema_data.get("file_count", len(compact_tables)),
                "table_names": list(compact_tables.keys()),
                "tables": compact_tables,
            },
            indent=2,
            default=str,
        )
        prompt = DOCUMENT_SQL_SYSTEM_PROMPT.format(
            schema_context=schema_summary,
            file_name=schema_data.get("file_name", "uploaded_files"),
        )
        return self.run_question(
            question=question,
            chat_history=chat_history,
            api_key=api_key,
            model=model,
            system_prompt_override=prompt,
        )

    def explain_sql(
        self,
        sql: str,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        """Generate a human-friendly explanation of a SQL query."""
        llm = self._create_llm(api_key=api_key, model=model)
        prompt = SQL_EXPLANATION_PROMPT.format(sql=sql.strip())
        resp = llm.invoke([HumanMessage(content=prompt)])
        return _extract_text_content(resp.content)

    def correct_sql(
        self,
        question: str,
        sql: str,
        error: str,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> AgentResponse:
        """Use Gemini + Database MCP tools to diagnose and fix a failing SQL query."""
        recovery_question = SQL_ERROR_RECOVERY_PROMPT.format(
            question=question or "Fix the failing SQL query",
            sql=sql,
            error=error,
        )
        return self.run_question(recovery_question, api_key=api_key, model=model)
