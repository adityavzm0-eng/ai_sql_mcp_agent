"""Independent Sequential Thinking MCP Server (stdio transport).

Supports structured step-by-step decomposition of complex analytical questions
and SQL query planning workflows.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_servers._common import create_mcp_server, to_json_text
from utils.logger import get_logger

logger = get_logger("sequential_thinking_mcp_server")

mcp = create_mcp_server(
    name="sequential-thinking-mcp-server",
    instructions=(
        "Sequential Thinking MCP Server for decomposing complex analytical questions "
        "into verifiable SQL reasoning steps and multi-step execution plans."
    ),
)

_REASONING_CHAIN: List[Dict[str, Any]] = []


@mcp.tool()
def seq_plan_sql_workflow(question: str, schema_hint: str = "") -> str:
    """Break a complex natural-language analytical question into structured SQL planning steps.

    Args:
        question: The user's analytical or SQL question.
        schema_hint: Optional summary of available tables/columns.
    """
    q_lower = question.lower()
    has_comparison = any(w in q_lower for w in ["compare", "vs", "versus", "growth", "trend", "month", "quarter", "year"])
    has_ranking = any(w in q_lower for w in ["top", "best", "highest", "lowest", "rank", "bottom", "most"])
    has_aggregation = any(w in q_lower for w in ["total", "sum", "average", "avg", "count", "revenue", "profit", "per"])

    steps = [
        {
            "step": 1,
            "phase": "Intent & Metrics",
            "action": "Identify target metrics, dimensions, and time filters from the question.",
            "detected_signals": {
                "aggregation": has_aggregation,
                "ranking": has_ranking,
                "comparison_or_trend": has_comparison,
            },
        },
        {
            "step": 2,
            "phase": "Schema & Join Discovery",
            "action": "Inspect database tables, columns, and foreign-key join paths via Database MCP tools.",
            "schema_hint_provided": bool(schema_hint.strip()),
        },
        {
            "step": 3,
            "phase": "SQL Construction",
            "action": (
                "Draft a single read-only SELECT/WITH query using explicit JOINs, "
                "GROUP BY for aggregations, ORDER BY + LIMIT for rankings, and NULL-safe expressions."
            ),
        },
        {
            "step": 4,
            "phase": "Validation & Self-Correction",
            "action": "Validate SQL safety, execute against the database, and revise if any column/syntax error occurs.",
        },
        {
            "step": 5,
            "phase": "Synthesis & Visualization",
            "action": "Explain the SQL logic clearly and summarize key insights from the returned rows.",
        },
    ]

    return to_json_text(
        {
            "success": True,
            "question": question,
            "recommended_steps": steps,
        }
    )


@mcp.tool()
def seq_record_thought(
    step_number: int,
    title: str,
    thought: str,
    next_step_needed: bool = True,
    total_steps: int = 4,
) -> str:
    """Record a single reasoning step in a multi-step analytical workflow.

    Args:
        step_number: Current step index (1-based).
        title: Short label for this reasoning step.
        thought: Detailed analytical reasoning for this step.
        next_step_needed: Whether additional steps remain.
        total_steps: Estimated total steps for the plan.
    """
    entry = {
        "step_number": int(step_number),
        "total_steps": max(int(total_steps), int(step_number)),
        "title": title.strip(),
        "thought": thought.strip(),
        "next_step_needed": bool(next_step_needed),
    }
    _REASONING_CHAIN.append(entry)
    return to_json_text(
        {
            "success": True,
            "recorded": entry,
            "chain_length": len(_REASONING_CHAIN),
        }
    )


@mcp.tool()
def seq_get_reasoning_chain() -> str:
    """Retrieve all reasoning steps recorded in the current thinking session."""
    return to_json_text(
        {
            "success": True,
            "chain_length": len(_REASONING_CHAIN),
            "steps": list(_REASONING_CHAIN),
        }
    )


@mcp.tool()
def seq_reset_reasoning_chain() -> str:
    """Clear the stored sequential thinking chain before starting a new question."""
    cleared = len(_REASONING_CHAIN)
    _REASONING_CHAIN.clear()
    return to_json_text({"success": True, "cleared_steps": cleared})


if __name__ == "__main__":
    logger.info("Starting Sequential Thinking MCP Server")
    mcp.run(transport="stdio")
