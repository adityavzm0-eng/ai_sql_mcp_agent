"""Independent Fetch MCP Server (stdio transport).

Retrieves and parses documentation/content from permitted external URLs
with SSRF protections and domain allowlisting.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import List

import httpx
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from configuration.settings import SecurityConfig
from mcp_servers._common import create_mcp_server, to_json_text
from utils.logger import get_logger
from utils.security import validate_fetch_url

logger = get_logger("fetch_mcp_server")

mcp = create_mcp_server(
    name="fetch-mcp-server",
    instructions=(
        "Fetch MCP Server for retrieving and parsing external documentation "
        "from permitted public URLs."
    ),
)


def _extract_readable_text(html_or_text: str, content_type: str) -> tuple[str, List[str]]:
    if "html" not in content_type.lower():
        return html_or_text.strip(), []

    soup = BeautifulSoup(html_or_text, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
        tag.decompose()

    headings = [
        h.get_text(" ", strip=True)
        for h in soup.find_all(["h1", "h2", "h3"])
        if h.get_text(strip=True)
    ]
    text = soup.get_text(separator="\n")
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned, headings[:25]


@mcp.tool()
def fetch_list_allowed_domains() -> str:
    """List the domains currently permitted by the Fetch MCP Server policy."""
    sec = SecurityConfig()
    return to_json_text(
        {
            "success": True,
            "allowed_domains": sec.fetch_allowed_domains,
            "max_content_chars": sec.fetch_max_content_chars,
        }
    )


@mcp.tool()
def fetch_url(url: str, max_chars: int = 8000) -> str:
    """Retrieve clean readable content from a permitted external HTTP/HTTPS URL.

    Args:
        url: Target URL to fetch (must match allowed domains and pass SSRF checks).
        max_chars: Maximum characters to return.
    """
    sec = SecurityConfig()
    is_valid, reason_or_url = validate_fetch_url(
        url,
        allowed_domains=sec.fetch_allowed_domains,
        resolve_dns=True,
    )
    if not is_valid:
        return to_json_text({"success": False, "url": url, "error": reason_or_url})

    try:
        cap = max(500, min(int(max_chars), sec.fetch_max_content_chars))
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            resp = client.get(
                reason_or_url,
                headers={"User-Agent": "AI-SQL-Multi-MCP-Agent/1.0"},
            )
            resp.raise_for_status()
            # Re-validate final redirected URL if redirected
            final_url = str(resp.url)
            final_ok, final_msg = validate_fetch_url(
                final_url,
                allowed_domains=sec.fetch_allowed_domains,
                resolve_dns=False,
            )
            if not final_ok:
                return to_json_text({"success": False, "url": final_url, "error": final_msg})

            ctype = resp.headers.get("content-type", "text/plain")
            text_body, headings = _extract_readable_text(resp.text, ctype)
            truncated = len(text_body) > cap
            return to_json_text(
                {
                    "success": True,
                    "url": final_url,
                    "status_code": resp.status_code,
                    "content_type": ctype,
                    "headings": headings,
                    "truncated": truncated,
                    "content": text_body[:cap],
                }
            )
    except Exception as exc:
        logger.warning("fetch_url failed for %s: %s", url, exc)
        return to_json_text({"success": False, "url": url, "error": str(exc)})


@mcp.tool()
def fetch_extract_doc_sections(url: str, keyword: str = "", max_chars: int = 8000) -> str:
    """Fetch an external documentation page and extract sections matching a keyword.

    Args:
        url: Permitted documentation URL.
        keyword: Optional keyword to filter relevant paragraphs/lines.
        max_chars: Maximum characters to return.
    """
    import json

    raw_result = json.loads(fetch_url(url=url, max_chars=max(max_chars, 12000)))
    if not raw_result.get("success"):
        return to_json_text(raw_result)

    content = raw_result.get("content", "")
    kw = keyword.strip().lower()
    if kw:
        lines = content.splitlines()
        matched_indices = set()
        for idx, line in enumerate(lines):
            if kw in line.lower():
                for offset in range(max(0, idx - 2), min(len(lines), idx + 4)):
                    matched_indices.add(offset)
        if matched_indices:
            filtered = "\n".join(lines[i] for i in sorted(matched_indices))
        else:
            filtered = f"No lines matched '{keyword}'. Showing top excerpt:\n" + content[:2000]
    else:
        filtered = content

    cap = max(500, int(max_chars))
    return to_json_text(
        {
            "success": True,
            "url": raw_result.get("url"),
            "keyword": keyword,
            "headings": raw_result.get("headings", []),
            "truncated": len(filtered) > cap,
            "content": filtered[:cap],
        }
    )


if __name__ == "__main__":
    logger.info("Starting Fetch MCP Server")
    mcp.run(transport="stdio")
