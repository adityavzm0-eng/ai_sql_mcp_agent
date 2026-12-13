"""Tests for Multi-Document SQL MCP Server, Search, and strict document-only Gemini agent rules."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.llm_agent import GeminiMCPAgent
from configuration.settings import reload_settings
from mcp_client.client import MultiMCPClient


def test_document_sql_mcp_lifecycle_multi_file_and_search():
    settings = reload_settings()
    uploads_dir = settings.project_root / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    emp_csv = uploads_dir / "test_employees.csv"
    pd.DataFrame(
        [
            {"employee_id": 1, "name": "Alice", "dept_code": "ENG", "salary": 145000},
            {"employee_id": 2, "name": "Bob", "dept_code": "SLS", "salary": 98000},
            {"employee_id": 3, "name": "Charlie", "dept_code": "ENG", "salary": 175000},
        ]
    ).to_csv(emp_csv, index=False)

    dept_xlsx = uploads_dir / "test_departments.xlsx"
    pd.DataFrame(
        [
            {"dept_code": "ENG", "dept_name": "Engineering", "budget": 500000},
            {"dept_code": "SLS", "dept_name": "Sales", "budget": 300000},
        ]
    ).to_excel(dept_xlsx, index=False)

    client = MultiMCPClient(
        settings=settings,
        server_definitions=settings.get_document_sql_server_definitions(),
    )
    try:
        statuses = client.connect_all()
        assert statuses["document_sql"].status == "connected"

        # 1. Clear state -> verify no-document guard works
        client.call_tool("clear_active_document")
        no_doc = client.call_tool("get_active_schema").parsed_json
        assert no_doc["loaded"] is False

        blocked_sql = client.call_tool("execute_sql_on_document", {"sql": "SELECT 1"}).parsed_json
        assert blocked_sql["success"] is False

        agent = GeminiMCPAgent(mcp_client=client, settings=settings)
        blocked_agent = agent.run_document_question("Find the highest-paid employee.")
        assert blocked_agent.success is False
        assert "upload a csv or excel file" in blocked_agent.error.lower()

        # 2. Load MULTIPLE files simultaneously via load_uploaded_documents
        multi_res = client.call_tool(
            "load_uploaded_documents",
            {
                "files_json": json.dumps(
                    [
                        {"file_path": "test_employees.csv", "sheet_name": ""},
                        {"file_path": "test_departments.xlsx", "sheet_name": ""},
                    ]
                )
            },
        ).parsed_json
        assert multi_res["success"] is True
        assert multi_res["file_count"] == 2
        assert set(multi_res["table_names"]) == {"test_employees", "test_departments"}

        # Cross-file JOIN query
        join_res = client.call_tool(
            "execute_sql_on_document",
            {
                "sql": (
                    "SELECT e.name, d.dept_name, e.salary "
                    "FROM test_employees e "
                    "JOIN test_departments d ON e.dept_code = d.dept_code "
                    "ORDER BY e.salary DESC LIMIT 1"
                )
            },
        ).parsed_json
        assert join_res["success"] is True
        assert join_res["rows"][0]["name"] == "Charlie"
        assert join_res["rows"][0]["dept_name"] == "Engineering"

        # 3. Search across multiple uploaded files
        search_res = client.call_tool("search_uploaded_documents", {"query": "ENG"}).parsed_json
        assert search_res["success"] is True
        assert search_res["tables_matched"] == 2
        assert search_res["total_row_matches"] == 3  # 2 rows in employees + 1 row in departments

        # 4. Replacing with single Excel removes employees table completely
        replaced = client.call_tool("load_uploaded_document", {"file_path": "test_departments.xlsx"}).parsed_json
        assert replaced["success"] is True
        assert replaced["file_count"] == 1
        assert list(replaced["tables"].keys()) == ["test_departments"]

        stale_res = client.call_tool("execute_sql_on_document", {"sql": "SELECT * FROM test_employees"}).parsed_json
        assert stale_res["success"] is False

        # 5. Live Gemini check across multiple uploaded files
        if settings.gemini.is_configured:
            client.call_tool(
                "load_uploaded_documents",
                {
                    "files_json": json.dumps(
                        [
                            {"file_path": "test_employees.csv", "sheet_name": ""},
                            {"file_path": "test_departments.xlsx", "sheet_name": ""},
                        ]
                    )
                },
            )
            r1 = agent.run_document_question(
                "Find the highest-paid employee and show their full department name."
            )
            assert r1.success is True, f"Gemini failed: {r1.error}"
            assert "Charlie" in r1.answer
            assert "Engineering" in r1.answer

            r2 = agent.run_document_question(
                "What is the budget of that department?",
                chat_history=[
                    {
                        "role": "user",
                        "content": "Find the highest-paid employee and show their full department name.",
                    },
                    {"role": "assistant", "content": r1.answer},
                ],
            )
            assert r2.success is True
            assert "500" in r2.answer

            r3 = agent.run_document_question("What is the customer shipping cost?")
            assert r3.success is True
            ans_lower = r3.answer.lower()
            assert any(
                phrase in ans_lower
                for phrase in ("not available", "does not contain", "no column", "not present", "not included")
            )
    finally:
        client.call_tool("clear_active_document")
        client.close()
        for f in (emp_csv, dept_xlsx):
            if f.exists():
                f.unlink()
