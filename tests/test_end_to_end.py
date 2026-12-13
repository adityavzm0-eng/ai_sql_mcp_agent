"""End-to-end tests covering dynamic MCP->LangChain binding, multi-step SQL self-correction, charts, and history."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, List
from unittest.mock import patch

import pandas as pd
from langchain_core.messages import AIMessage

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.chart_generator import build_plotly_chart
from backend.history_manager import QueryHistoryEntry, QueryHistoryManager
from backend.llm_agent import GeminiMCPAgent
from mcp_client.client import MultiMCPClient


class _FakeBoundLLM:
    """Simulates Gemini multi-step tool calling including SQL error self-correction."""

    def __init__(self) -> None:
        self.step = 0

    def invoke(self, messages: List[Any]) -> AIMessage:
        self.step += 1
        if self.step == 1:
            # Step 1: Plan workflow via Sequential Thinking MCP + inspect DB schema via Database MCP
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "sequential_thinking__seq_plan_sql_workflow",
                        "args": {"question": "Top 3 customers by completed order revenue"},
                        "id": "call_1",
                    },
                    {
                        "name": "database__db_get_schema",
                        "args": {"table_name": "", "include_sample_rows": False},
                        "id": "call_2",
                    },
                ],
            )
        if self.step == 2:
            # Step 2: Intentionally run a broken column name first to test error recovery
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "database__db_execute_sql",
                        "args": {"sql": "SELECT nonexistent_col FROM customers"},
                        "id": "call_3",
                    }
                ],
            )
        if self.step == 3:
            # Step 3: Self-correct SQL after observing error in ToolMessage
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "database__db_execute_sql",
                        "args": {
                            "sql": (
                                "SELECT c.full_name, SUM(oi.line_total) AS total_revenue "
                                "FROM customers c "
                                "JOIN orders o ON c.customer_id = o.customer_id "
                                "JOIN order_items oi ON o.order_id = oi.order_id "
                                "WHERE o.status = 'completed' "
                                "GROUP BY c.customer_id, c.full_name "
                                "ORDER BY total_revenue DESC LIMIT 3"
                            )
                        },
                        "id": "call_4",
                    }
                ],
            )
        # Step 4: Final explanation grounded in tool output
        return AIMessage(
            content=(
                "### SQL Query\n"
                "```sql\n"
                "SELECT c.full_name, SUM(oi.line_total) AS total_revenue\n"
                "FROM customers c\n"
                "JOIN orders o ON c.customer_id = o.customer_id\n"
                "JOIN order_items oi ON o.order_id = oi.order_id\n"
                "WHERE o.status = 'completed'\n"
                "GROUP BY c.customer_id, c.full_name\n"
                "ORDER BY total_revenue DESC LIMIT 3\n"
                "```\n\n"
                "### SQL Explanation\n"
                "Joins `customers`, `orders`, and `order_items`, filters to completed orders, "
                "aggregates line totals per customer, and returns the top 3 spenders."
            )
        )


class _FakeChatGemini:
    def bind_tools(self, tools: List[Any]) -> _FakeBoundLLM:
        assert len(tools) >= 20, f"Expected dynamically discovered MCP tools, got {len(tools)}"
        return _FakeBoundLLM()


def test_end_to_end_agent_workflow_charts_and_history(tmp_path: Path):
    client = MultiMCPClient()
    try:
        statuses = client.connect_all()
        assert all(s.status == "connected" for s in statuses.values())

        agent = GeminiMCPAgent(mcp_client=client)

        with patch.object(agent, "_create_llm", return_value=_FakeChatGemini()):
            resp = agent.run_question(
                question="Who are the top 3 customers by completed order revenue?",
                chat_history=[{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}],
            )

        assert resp.success is True, f"Agent failed: {resp.error}"
        assert resp.row_count == 3
        assert resp.columns == ["full_name", "total_revenue"]
        assert "SUM(oi.line_total)" in resp.sql_query
        assert len(resp.tool_traces) == 4
        # Verify error recovery happened in trace #3 -> #4
        assert resp.tool_traces[2].success is False
        assert resp.tool_traces[3].success is True

        # Verify Plotly visualization from real MCP SQL output
        df = pd.DataFrame(resp.rows)
        fig = build_plotly_chart(df, chart_type="auto")
        assert fig is not None

        # Verify persistent history storage
        hist_mgr = QueryHistoryManager(tmp_path / "test_history.db")
        row_id = hist_mgr.add_entry(
            QueryHistoryEntry(
                question="Who are the top 3 customers by completed order revenue?",
                sql_query=resp.sql_query,
                explanation=resp.sql_explanation,
                row_count=resp.row_count,
                execution_time_ms=resp.execution_time_ms,
                status="success",
                tools_used=[f"{t.server_name}:{t.tool_name}" for t in resp.tool_traces],
                db_target="sqlite:///ecommerce_analytics.db",
            )
        )
        assert row_id > 0
        entries = hist_mgr.list_entries()
        assert len(entries) == 1
        assert entries[0].row_count == 3
    finally:
        client.close()


def test_streamlit_app_imports_cleanly():
    import frontend.streamlit_app as st_app

    assert hasattr(st_app, "main")
