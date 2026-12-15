"""Centralized application settings and MCP server registry definitions."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    """Load environment variables from .env in project root if present."""
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)


_load_env()


def _parse_bool(value: Optional[str], default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv_list(value: Optional[str], default: List[str]) -> List[str]:
    if value is None or not value.strip():
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass
class GeminiConfig:
    """Configuration for Google Gemini LLM."""

    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip(), repr=False)
    model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip())
    temperature: float = field(default_factory=lambda: float(os.getenv("GEMINI_TEMPERATURE", "0.1")))

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key != "your_gemini_api_key_here")


@dataclass
class DatabaseConfig:
    """Configuration for SQLite or MySQL database connections."""

    db_type: str = field(default_factory=lambda: os.getenv("DB_TYPE", "sqlite").strip().lower())
    sqlite_path: str = field(
        default_factory=lambda: os.getenv("SQLITE_DB_PATH", "database/ecommerce_analytics.db").strip()
    )
    mysql_host: str = field(default_factory=lambda: os.getenv("MYSQL_HOST", "localhost").strip())
    mysql_port: int = field(default_factory=lambda: int(os.getenv("MYSQL_PORT", "3306")))
    mysql_user: str = field(default_factory=lambda: os.getenv("MYSQL_USER", "").strip())
    mysql_password: str = field(default_factory=lambda: os.getenv("MYSQL_PASSWORD", ""), repr=False)
    mysql_database: str = field(default_factory=lambda: os.getenv("MYSQL_DATABASE", "").strip())

    def resolved_sqlite_path(self) -> Path:
        path = Path(self.sqlite_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.resolve()

    def build_sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy connection URL without exposing it in logs."""
        if self.db_type == "sqlite":
            resolved = self.resolved_sqlite_path()
            return f"sqlite:///{resolved.as_posix()}"
        if self.db_type == "mysql":
            from urllib.parse import quote_plus

            user = quote_plus(self.mysql_user)
            password = quote_plus(self.mysql_password)
            return (
                f"mysql+pymysql://{user}:{password}"
                f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"
            )
        raise ValueError(f"Unsupported DB_TYPE: {self.db_type!r}. Supported: 'sqlite', 'mysql'.")

    def masked_summary(self) -> str:
        """Return a credential-safe summary of the active database target."""
        if self.db_type == "sqlite":
            return f"sqlite:///{self.resolved_sqlite_path().name}"
        if self.db_type == "mysql":
            return f"mysql+pymysql://{self.mysql_user or 'user'}@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
        return f"unknown://{self.db_type}"


@dataclass
class SecurityConfig:
    """Security controls across SQL execution, Filesystem access, and Fetch."""

    read_only_mode: bool = field(default_factory=lambda: _parse_bool(os.getenv("READ_ONLY_MODE"), True))
    max_query_rows: int = field(default_factory=lambda: int(os.getenv("MAX_QUERY_ROWS", "500")))
    query_timeout_seconds: int = field(default_factory=lambda: int(os.getenv("QUERY_TIMEOUT_SECONDS", "15")))
    allowed_data_dirs: List[str] = field(
        default_factory=lambda: _parse_csv_list(os.getenv("ALLOWED_DATA_DIRS"), ["sample_data", "uploads"])
    )
    fetch_allowed_domains: List[str] = field(
        default_factory=lambda: _parse_csv_list(
            os.getenv("FETCH_ALLOWED_DOMAINS"),
            [
                "docs.python.org",
                "sqlite.org",
                "dev.mysql.com",
                "pandas.pydata.org",
                "plotly.com",
                "modelcontextprotocol.io",
                "raw.githubusercontent.com",
            ],
        )
    )
    fetch_max_content_chars: int = field(default_factory=lambda: int(os.getenv("FETCH_MAX_CONTENT_CHARS", "15000")))

    def resolved_allowed_dirs(self) -> List[Path]:
        dirs: List[Path] = []
        for entry in self.allowed_data_dirs:
            p = Path(entry)
            if not p.is_absolute():
                p = PROJECT_ROOT / p
            p.mkdir(parents=True, exist_ok=True)
            dirs.append(p.resolve())
        return dirs


@dataclass
class MCPServerDefinition:
    """Definition for launching an MCP server subprocess via stdio."""

    name: str
    display_name: str
    description: str
    script_path: Path
    command: str = field(default_factory=lambda: sys.executable)
    args: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    enabled_by_default: bool = True

    def full_args(self) -> List[str]:
        return [str(self.script_path), *self.args]


@dataclass
class AppSettings:
    """Top-level configuration container for the entire application."""

    project_root: Path = PROJECT_ROOT
    gemini: GeminiConfig = field(default_factory=GeminiConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    github_token: str = field(default_factory=lambda: os.getenv("GITHUB_TOKEN", "").strip(), repr=False)
    github_default_owner: str = field(default_factory=lambda: os.getenv("GITHUB_DEFAULT_OWNER", "").strip())
    github_default_repo: str = field(default_factory=lambda: os.getenv("GITHUB_DEFAULT_REPO", "").strip())
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").strip().upper())

    def get_mcp_server_definitions(self) -> Dict[str, MCPServerDefinition]:
        """Build definitions for all 5 independent MCP servers."""
        servers_dir = self.project_root / "mcp_servers"
        pythonpath_root = str(self.project_root)

        base_env = {
            "PYTHONPATH": pythonpath_root,
            "PYTHONIOENCODING": "utf-8",
            "LOG_LEVEL": self.log_level,
        }

        db_env = {
            **base_env,
            "DB_TYPE": self.database.db_type,
            "SQLITE_DB_PATH": str(self.database.resolved_sqlite_path()),
            "MYSQL_HOST": self.database.mysql_host,
            "MYSQL_PORT": str(self.database.mysql_port),
            "MYSQL_USER": self.database.mysql_user,
            "MYSQL_PASSWORD": self.database.mysql_password,
            "MYSQL_DATABASE": self.database.mysql_database,
            "READ_ONLY_MODE": str(self.security.read_only_mode).lower(),
            "MAX_QUERY_ROWS": str(self.security.max_query_rows),
            "QUERY_TIMEOUT_SECONDS": str(self.security.query_timeout_seconds),
        }

        fs_env = {
            **base_env,
            "ALLOWED_DATA_DIRS": ",".join(str(p) for p in self.security.resolved_allowed_dirs()),
        }

        gh_env = {
            **base_env,
            "GITHUB_TOKEN": self.github_token,
            "GITHUB_DEFAULT_OWNER": self.github_default_owner,
            "GITHUB_DEFAULT_REPO": self.github_default_repo,
        }

        fetch_env = {
            **base_env,
            "FETCH_ALLOWED_DOMAINS": ",".join(self.security.fetch_allowed_domains),
            "FETCH_MAX_CONTENT_CHARS": str(self.security.fetch_max_content_chars),
        }

        return {
            "database": MCPServerDefinition(
                name="database",
                display_name="Database MCP Server",
                description="Inspect schemas, list tables, explain structures, and run validated read-only SQL queries.",
                script_path=servers_dir / "database_mcp_server.py",
                env=db_env,
            ),
            "filesystem": MCPServerDefinition(
                name="filesystem",
                display_name="Filesystem MCP Server",
                description="Read CSV/Excel files, extract column metadata, and analyze local datasets.",
                script_path=servers_dir / "filesystem_mcp_server.py",
                env=fs_env,
            ),
            "github": MCPServerDefinition(
                name="github",
                display_name="GitHub MCP Server",
                description="Access GitHub repositories, documentation, and source files.",
                script_path=servers_dir / "github_mcp_server.py",
                env=gh_env,
            ),
            "sequential_thinking": MCPServerDefinition(
                name="sequential_thinking",
                display_name="Sequential Thinking MCP Server",
                description="Decompose complex analytical questions into structured SQL reasoning steps.",
                script_path=servers_dir / "sequential_thinking_mcp_server.py",
                env=dict(base_env),
            ),
            "fetch": MCPServerDefinition(
                name="fetch",
                display_name="Fetch MCP Server",
                description="Retrieve and parse documentation from permitted external URLs.",
                script_path=servers_dir / "fetch_mcp_server.py",
                env=fetch_env,
            ),
        }

    def get_document_sql_server_definitions(self) -> Dict[str, MCPServerDefinition]:
        """Build definition for the focused Document & SQLite MCP server."""
        servers_dir = self.project_root / "mcp_servers"
        uploads_dir = (self.project_root / "uploads").resolve()
        uploads_dir.mkdir(parents=True, exist_ok=True)
        active_db = (self.project_root / "database" / "active_document.db").resolve()
        active_db.parent.mkdir(parents=True, exist_ok=True)

        env = {
            "PYTHONPATH": str(self.project_root),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
            "LOG_LEVEL": self.log_level,
            "UPLOADS_DIR": str(uploads_dir),
            "ACTIVE_DOC_DB_PATH": str(active_db),
        }
        return {
            "document_sql": MCPServerDefinition(
                name="document_sql",
                display_name="Document SQL MCP Server",
                description="Loads uploaded CSV/Excel files and executes read-only SQL strictly on the active document.",
                script_path=servers_dir / "document_sql_mcp_server.py",
                env=env,
            )
        }


_cached_settings: Optional[AppSettings] = None


def get_settings() -> AppSettings:
    """Return cached AppSettings instance."""
    global _cached_settings
    if _cached_settings is None:
        _cached_settings = AppSettings()
    return _cached_settings


def reload_settings() -> AppSettings:
    """Reload settings from environment and return new AppSettings instance."""
    global _cached_settings
    _load_env()
    _cached_settings = AppSettings()
    return _cached_settings
