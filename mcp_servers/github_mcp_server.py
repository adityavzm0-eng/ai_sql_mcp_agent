"""Independent GitHub MCP Server (stdio transport).

Accesses GitHub repositories, documentation, directory trees, and source files
via the GitHub REST API with optional token authentication.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp_servers._common import create_mcp_server, to_json_text
from utils.logger import get_logger
from utils.security import mask_secrets

logger = get_logger("github_mcp_server")

GITHUB_API_BASE = "https://api.github.com"

mcp = create_mcp_server(
    name="github-mcp-server",
    instructions=(
        "GitHub MCP Server for inspecting repositories, reading project documentation "
        "(README/docs), browsing directory contents, and retrieving source files."
    ),
)


def _resolve_repo(owner: str, repo: str) -> tuple[str, str]:
    resolved_owner = (owner or os.getenv("GITHUB_DEFAULT_OWNER", "")).strip()
    resolved_repo = (repo or os.getenv("GITHUB_DEFAULT_REPO", "")).strip()
    if not resolved_owner or not resolved_repo:
        raise ValueError(
            "Both 'owner' and 'repo' are required (or configure GITHUB_DEFAULT_OWNER and GITHUB_DEFAULT_REPO)."
        )
    return resolved_owner, resolved_repo


def _github_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "AI-SQL-Multi-MCP-Agent/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _gh_get(endpoint: str, params: Dict[str, Any] | None = None) -> Dict[str, Any] | List[Any]:
    url = f"{GITHUB_API_BASE}{endpoint}"
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        resp = client.get(url, headers=_github_headers(), params=params)
        if resp.status_code >= 400:
            raise RuntimeError(f"GitHub API HTTP {resp.status_code}: {resp.text[:300]}")
        return resp.json()


@mcp.tool()
def gh_get_repo_info(owner: str = "", repo: str = "") -> str:
    """Retrieve metadata for a GitHub repository (description, language, default branch, stars).

    Args:
        owner: GitHub username or organization.
        repo: Repository name.
    """
    try:
        o, r = _resolve_repo(owner, repo)
        data = _gh_get(f"/repos/{o}/{r}")
        if not isinstance(data, dict):
            raise RuntimeError("Unexpected GitHub API response format.")
        return to_json_text(
            {
                "success": True,
                "full_name": data.get("full_name"),
                "description": data.get("description"),
                "default_branch": data.get("default_branch"),
                "language": data.get("language"),
                "stargazers_count": data.get("stargazers_count"),
                "open_issues_count": data.get("open_issues_count"),
                "topics": data.get("topics", []),
                "html_url": data.get("html_url"),
            }
        )
    except Exception as exc:
        logger.warning("gh_get_repo_info error: %s", mask_secrets(str(exc)))
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})


@mcp.tool()
def gh_list_repo_files(owner: str = "", repo: str = "", path: str = "", branch: str = "") -> str:
    """List files and subdirectories at a given path in a GitHub repository.

    Args:
        owner: GitHub repository owner.
        repo: GitHub repository name.
        path: Directory path inside the repository (empty for root).
        branch: Optional branch/tag/commit ref.
    """
    try:
        o, r = _resolve_repo(owner, repo)
        clean_path = path.strip("/")
        params = {"ref": branch.strip()} if branch.strip() else None
        endpoint = f"/repos/{o}/{r}/contents/{clean_path}" if clean_path else f"/repos/{o}/{r}/contents"
        data = _gh_get(endpoint, params=params)
        if not isinstance(data, list):
            raise RuntimeError("Target path is a file, not a directory. Use gh_get_file_content instead.")
        entries = [
            {
                "name": item.get("name"),
                "path": item.get("path"),
                "type": item.get("type"),
                "size": item.get("size"),
            }
            for item in data
        ]
        return to_json_text({"success": True, "repository": f"{o}/{r}", "path": clean_path or "/", "entries": entries})
    except Exception as exc:
        logger.warning("gh_list_repo_files error: %s", mask_secrets(str(exc)))
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})


@mcp.tool()
def gh_read_documentation(
    owner: str = "",
    repo: str = "",
    doc_path: str = "README.md",
    branch: str = "",
    max_chars: int = 12000,
) -> str:
    """Read README.md or other Markdown documentation from a GitHub repository.

    Args:
        owner: GitHub repository owner.
        repo: GitHub repository name.
        doc_path: Documentation path in the repo (default README.md).
        branch: Optional branch name.
        max_chars: Maximum characters to return.
    """
    return gh_get_file_content(
        file_path=doc_path,
        owner=owner,
        repo=repo,
        branch=branch,
        max_chars=max_chars,
    )


@mcp.tool()
def gh_get_file_content(
    file_path: str,
    owner: str = "",
    repo: str = "",
    branch: str = "",
    max_chars: int = 12000,
) -> str:
    """Retrieve the text content of a source or documentation file from a GitHub repository.

    Args:
        file_path: Path to the file inside the repository (e.g. 'src/schema.sql').
        owner: GitHub repository owner.
        repo: GitHub repository name.
        branch: Optional branch/ref name.
        max_chars: Maximum characters to return (capped at 30000).
    """
    try:
        o, r = _resolve_repo(owner, repo)
        clean_path = file_path.strip("/")
        if not clean_path:
            raise ValueError("file_path must not be empty.")
        params = {"ref": branch.strip()} if branch.strip() else None
        data = _gh_get(f"/repos/{o}/{r}/contents/{clean_path}", params=params)
        if not isinstance(data, dict) or data.get("type") != "file":
            raise RuntimeError(f"Path '{clean_path}' is not a readable file.")

        encoded = data.get("content", "")
        raw_bytes = base64.b64decode(encoded)
        text_content = raw_bytes.decode("utf-8", errors="replace")
        cap = max(500, min(int(max_chars), 30000))
        truncated = len(text_content) > cap
        return to_json_text(
            {
                "success": True,
                "repository": f"{o}/{r}",
                "path": clean_path,
                "size_bytes": data.get("size"),
                "truncated": truncated,
                "content": text_content[:cap],
            }
        )
    except Exception as exc:
        logger.warning("gh_get_file_content error: %s", mask_secrets(str(exc)))
        return to_json_text({"success": False, "error": mask_secrets(str(exc))})


if __name__ == "__main__":
    logger.info("Starting GitHub MCP Server")
    mcp.run(transport="stdio")
