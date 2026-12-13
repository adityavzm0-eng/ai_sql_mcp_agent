"""Backend orchestration, visualization, and query history package."""

from backend.chart_generator import build_plotly_chart, recommend_chart_spec
from backend.history_manager import QueryHistoryEntry, QueryHistoryManager
from backend.llm_agent import AgentResponse, GeminiMCPAgent, ToolExecutionTrace

__all__ = [
    "AgentResponse",
    "GeminiMCPAgent",
    "QueryHistoryEntry",
    "QueryHistoryManager",
    "ToolExecutionTrace",
    "build_plotly_chart",
    "recommend_chart_spec",
]
