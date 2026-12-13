# AI-Powered SQL Query Writer and Multi-MCP Agent

A modular, production-style Generative AI application that converts natural language questions into validated read-only SQL queries, executes them against SQLite or MySQL databases, explains SQL logic, self-corrects errors, visualizes results with Plotly, and orchestrates **5 simultaneous Model Context Protocol (MCP) servers** through a centralized MCP Client powered by **Google Gemini** and **LangChain**.

---

## Architecture Overview

```text
User Question
      │
      ▼
Streamlit Dashboard (frontend/streamlit_app.py)
      │
      ▼
Gemini + LangChain Agent (backend/llm_agent.py)
      │
      ▼
Centralized Multi-MCP Client (mcp_client/client.py)
  ├─► Dynamic Tool Discovery (list_tools across all active sessions)
  └─► Dynamic Tool Execution (stdio JSON-RPC per-server tasks)
        ├── 1. Database MCP Server (mcp_servers/database_mcp_server.py)
        ├── 2. Filesystem MCP Server (mcp_servers/filesystem_mcp_server.py)
        ├── 3. GitHub MCP Server (mcp_servers/github_mcp_server.py)
        ├── 4. Sequential Thinking MCP Server (mcp_servers/sequential_thinking_mcp_server.py)
        └── 5. Fetch MCP Server (mcp_servers/fetch_mcp_server.py)
```

---

## Project Structure

```text
ai_sql_mcp_agent/
├── configuration/
│   ├── __init__.py
│   └── settings.py                  # Env settings, DB configs, MCP server registry
├── database/
│   ├── __init__.py
│   ├── connection.py                # SQLAlchemy engine, read-only guards, query runner
│   ├── sample_db.py                 # Auto-creates sample SQLite DB + CSV/Excel datasets
│   └── schema_inspector.py          # Automatic schema, PK/FK, and structure inspector
├── mcp_servers/
│   ├── __init__.py
│   ├── _common.py                   # MCP v2/v1 compatibility & JSON helper
│   ├── database_mcp_server.py       # Tables, schemas, SQL validation & execution
│   ├── filesystem_mcp_server.py     # Sandboxed CSV/Excel reading & dataset analysis
│   ├── github_mcp_server.py         # GitHub repo info, file tree, docs, source reader
│   ├── sequential_thinking_mcp_server.py  # Multi-step SQL planning & thought chain
│   └── fetch_mcp_server.py          # SSRF-safe allowlisted web doc fetcher
├── mcp_client/
│   ├── __init__.py
│   └── client.py                    # Centralized MultiMCPClient (concurrent stdio)
├── prompts/
│   ├── __init__.py
│   └── system_prompts.py            # Agent, explanation, and error-recovery prompts
├── backend/
│   ├── __init__.py
│   ├── llm_agent.py                 # Gemini + LangChain dynamic MCP tool-calling loop
│   ├── chart_generator.py           # Auto & custom Plotly chart builder
│   └── history_manager.py           # Persistent SQLite query history
├── utils/
│   ├── __init__.py
│   ├── logger.py                    # Stderr-only logger (safe for MCP stdio)
│   ├── security.py                  # Path sandboxing, SSRF checks, secret masking
│   └── sql_validator.py             # sqlparse AST single-statement read-only validator
├── frontend/
│   ├── __init__.py
│   └── streamlit_app.py             # Multi-tab Streamlit dashboard
├── tests/
│   ├── test_sql_validator.py
│   ├── test_database_mcp.py
│   ├── test_filesystem_mcp.py
│   ├── test_sequential_thinking_mcp.py
│   ├── test_github_and_fetch_mcp.py
│   ├── test_multi_mcp_client.py
│   └── test_end_to_end.py
├── requirements.txt
├── .env.example
└── run_app.bat
```

---

## Security & Reliability Controls

- **Read-Only Database Access by Default**: Enforced both at the SQLAlchemy connection level (`PRAGMA query_only = ON` on SQLite; `SET SESSION TRANSACTION READ ONLY` on MySQL) and via `sqlparse` AST validation (`utils/sql_validator.py`).
- **SQL Injection & Dangerous Operation Prevention**: Rejects multi-statement queries, DML/DDL (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `ATTACH`, `PRAGMA`, etc.), `INTO OUTFILE`, `LOAD_FILE`, and timing side-channels (`SLEEP`, `BENCHMARK`). Automatically bounds `SELECT` queries with a configurable `LIMIT`.
- **Sandboxed Filesystem MCP**: Path traversal (`../`) and arbitrary filesystem reads are blocked; only configured `ALLOWED_DATA_DIRS` (`sample_data/`, `uploads/`) are accessible.
- **SSRF-Safe Fetch MCP**: Rejects non-HTTP(S) schemes, `localhost`, private/loopback/link-local IP addresses (including post-DNS resolution), and enforces `FETCH_ALLOWED_DOMAINS`.
- **No Exposed Credentials**: Secrets live in `.env` (or Streamlit password inputs) and are masked in errors and logs.

---

## Setup Instructions

1. **Navigate to the project folder**:
   ```bash
   cd ai_sql_mcp_agent
   ```

2. **Install dependencies** (if not already installed in your virtual environment):
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**:
   Copy `.env.example` to `.env` and set your Google Gemini API key:
   ```bash
   copy .env.example .env
   ```
   Edit `.env`:
   ```env
   GEMINI_API_KEY=your_real_gemini_api_key
   GEMINI_MODEL=gemini-2.5-flash
   ```
   *(Optional)* Add `GITHUB_TOKEN` or MySQL credentials if connecting to private GitHub repos or a MySQL database.

4. **Run the test suite**:
   ```bash
   pytest tests -v
   ```

5. **Launch the Streamlit Dashboard**:
   ```bash
   streamlit run frontend/streamlit_app.py
   ```
   Or on Windows, double-click `run_app.bat`.
